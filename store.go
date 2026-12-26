package main

import (
	"database/sql"
	"fmt"
	"sort"
	"strings"

	_ "modernc.org/sqlite"
)

const missionStoreVersion = 1

// missionStore is the durable dispatch event stream, schema-compatible with
// dispatch.py's MissionStore (user_version 1, events + checkpoints).
type missionStore struct {
	db *sql.DB
}

func openMissionStore(path string) (*missionStore, error) {
	db, err := sql.Open("sqlite", path)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(1)
	var version int
	if err := db.QueryRow("PRAGMA user_version").Scan(&version); err != nil {
		db.Close()
		return nil, err
	}
	if version != 0 && version != missionStoreVersion {
		db.Close()
		return nil, fmt.Errorf("refusing foreign dispatch store format version %d", version)
	}
	if _, err := db.Exec("PRAGMA synchronous = FULL"); err != nil {
		db.Close()
		return nil, err
	}
	for _, stmt := range []string{
		"CREATE TABLE IF NOT EXISTS events(run TEXT, seq INTEGER, event TEXT, PRIMARY KEY(run, seq))",
		"CREATE TABLE IF NOT EXISTS checkpoints(run TEXT PRIMARY KEY, seq INTEGER, payload TEXT, state TEXT)",
	} {
		if _, err := db.Exec(stmt); err != nil {
			db.Close()
			return nil, err
		}
	}
	if version == 0 {
		if _, err := db.Exec("PRAGMA user_version = 1"); err != nil {
			db.Close()
			return nil, err
		}
	}
	return &missionStore{db: db}, nil
}

func (s *missionStore) has(run string) bool {
	var one int
	return s.db.QueryRow("SELECT 1 FROM checkpoints WHERE run = ?", run).Scan(&one) == nil
}

func (s *missionStore) save(run, payload, snapshot, event string) (int64, error) {
	tx, err := s.db.Begin()
	if err != nil {
		return 0, err
	}
	var seq int64
	if err := tx.QueryRow("SELECT COALESCE(MAX(seq), -1) + 1 FROM events WHERE run = ?", run).Scan(&seq); err != nil {
		tx.Rollback()
		return 0, err
	}
	if _, err := tx.Exec("INSERT INTO events(run, seq, event) VALUES (?, ?, ?)", run, seq, event); err != nil {
		tx.Rollback()
		return 0, err
	}
	if _, err := tx.Exec("INSERT INTO checkpoints(run, seq, payload, state) VALUES (?, ?, ?, ?)"+
		" ON CONFLICT(run) DO UPDATE SET seq = excluded.seq, payload = excluded.payload, state = excluded.state",
		run, seq, payload, snapshot); err != nil {
		tx.Rollback()
		return 0, err
	}
	if err := tx.Commit(); err != nil {
		return 0, err
	}
	return seq, nil
}

func (s *missionStore) load(run string) (string, string, int64, error) {
	var payload, snapshot string
	if err := s.db.QueryRow("SELECT payload, state FROM checkpoints WHERE run = ?", run).Scan(&payload, &snapshot); err != nil {
		return "", "", 0, fmt.Errorf("unknown run")
	}
	var count int64
	if err := s.db.QueryRow("SELECT COUNT(*) FROM events WHERE run = ?", run).Scan(&count); err != nil {
		return "", "", 0, err
	}
	return payload, snapshot, count, nil
}

func (s *missionStore) close() { s.db.Close() }

// dumpsSortedJSON mirrors json.dumps(value, sort_keys=True) for payload comparison.
func dumpsSortedJSON(v any) string {
	var b strings.Builder
	writeSortedJSON(&b, v, true)
	return b.String()
}

func writeSortedJSON(b *strings.Builder, v any, ascii bool) {
	switch x := v.(type) {
	case *OObj:
		keys := append([]string(nil), x.keys...)
		sortStrings(keys)
		b.WriteByte('{')
		for i, k := range keys {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(k, ascii))
			b.WriteString(": ")
			writeSortedJSON(b, x.vals[k], ascii)
		}
		b.WriteByte('}')
	case []any:
		b.WriteByte('[')
		for i, e := range x {
			if i > 0 {
				b.WriteString(", ")
			}
			writeSortedJSON(b, e, ascii)
		}
		b.WriteByte(']')
	default:
		compactWrite(b, v, ascii)
	}
}

func (m *mission) addPending(key string) {
	m.pending[key] = true
	for _, k := range m.pendingOrder {
		if k == key {
			return
		}
	}
	m.pendingOrder = append(m.pendingOrder, key)
}

func (m *mission) delPending(key string) {
	delete(m.pending, key)
	for i, k := range m.pendingOrder {
		if k == key {
			m.pendingOrder = append(m.pendingOrder[:i], m.pendingOrder[i+1:]...)
			return
		}
	}
}

func (m *mission) setResult(key string, res *OObj) {
	if _, ok := m.results[key]; !ok {
		m.resultOrder = append(m.resultOrder, key)
	}
	m.results[key] = res
}

func snapObjOf(v any) *OObj {
	if o, ok := v.(*OObj); ok {
		return o
	}
	return newOObj()
}

func snapArrOf(v any) []any {
	if a, ok := v.([]any); ok {
		return a
	}
	return nil
}

func snapIntOf(v any) int {
	switch n := v.(type) {
	case int64:
		return int(n)
	case int:
		return n
	case float64:
		return int(n)
	}
	return 0
}

func snapStrOf(v any) string {
	if s, ok := v.(string); ok {
		return s
	}
	return ""
}

func snapStrList(v any) []string {
	out := []string{}
	for _, e := range snapArrOf(v) {
		if s, ok := e.(string); ok {
			out = append(out, s)
		}
	}
	return out
}

func objToOrdered(o *OObj) Obj {
	out := Obj{}
	for _, k := range o.Keys() {
		v, _ := o.Get(k)
		out = append(out, KV{k, v})
	}
	return out
}

// snapshot mirrors Mission.snapshot() in dispatch.py, field order included.
func (m *mission) snapshot() *OObj {
	snap := newOObj()
	jobs := newOObj()
	for _, k := range m.jobOrder {
		jobs.Set(k, m.jobs[k])
	}
	snap.Set("jobs", jobs)
	snap.Set("order", strArr(m.order))
	snap.Set("blocked", m.blocked)
	snap.Set("roster", m.rosterObj)
	free := []any{}
	for _, seat := range m.free[m.freeHead:] {
		free = append(free, Arr{seat[0], seat[1]})
	}
	snap.Set("free", free)
	running := newOObj()
	for _, k := range m.runningKeys {
		seat := m.running[k]
		running.Set(k, Arr{seat[0], seat[1]})
	}
	snap.Set("running", running)
	results := newOObj()
	for _, k := range m.resultOrder {
		if r, ok := m.results[k]; ok {
			results.Set(k, r)
		}
	}
	snap.Set("results", results)
	pending := []string{}
	for _, k := range m.pendingOrder {
		if m.pending[k] {
			pending = append(pending, k)
		}
	}
	snap.Set("pending", strArr(pending))
	priority := newOObj()
	for _, k := range m.jobOrder {
		priority.Set(k, m.priority[k])
	}
	snap.Set("priority", priority)
	children := newOObj()
	for _, k := range m.jobOrder {
		children.Set(k, strArr(m.children[k]))
	}
	snap.Set("children", children)
	remaining := newOObj()
	for _, k := range m.jobOrder {
		remaining.Set(k, m.remaining[k])
	}
	snap.Set("remaining", remaining)
	ready := []any{}
	for _, r := range m.ready {
		ready = append(ready, Arr{r[0], r[1]})
	}
	snap.Set("ready", ready)
	snap.Set("paused", m.paused)
	snap.Set("approvals", strArr(m.approvals))
	approved := make([]string, 0, len(m.approved))
	for k := range m.approved {
		approved = append(approved, k)
	}
	sort.Strings(approved)
	snap.Set("approved", strArr(approved))
	uncertain := newOObj()
	for _, k := range m.uncOrder {
		if u, ok := m.uncertain[k]; ok {
			uncertain.Set(k, u)
		}
	}
	snap.Set("uncertain", uncertain)
	snap.Set("retried", strArr(m.retried))
	usage := newOObj()
	for _, k := range m.usageOrder {
		u := newOObj()
		spent := m.usage[k]
		names := make([]string, 0, len(spent))
		for n := range spent {
			names = append(names, n)
		}
		sortStrings(names)
		for _, n := range names {
			u.Set(n, spent[n])
		}
		usage.Set(k, u)
	}
	snap.Set("usage", usage)
	contracts := newOObj()
	for _, k := range m.jobOrder {
		contracts.Set(k, m.contracts[k])
	}
	snap.Set("contracts", contracts)
	return snap
}

// restoreMission mirrors Mission.restore() from a checkpoint payload + snapshot.
func restoreMission(payload, snap *OObj) (*mission, error) {
	m := &mission{jobs: map[string]*OObj{}, priority: map[string]int{}, children: map[string][]string{},
		remaining: map[string]int{}, ready: [][2]any{}, approved: map[string]bool{},
		uncertain: map[string]*OObj{}, running: map[string][2]string{}, pending: map[string]bool{},
		results: map[string]*OObj{}, usage: map[string]map[string]int64{}, contracts: map[string]*OObj{},
		blocked: newOObj()}
	if runV, ok := payload.Get("run"); ok {
		m.run = snapStrOf(runV)
	}
	jobsObj := snapObjOf(snapMust(snap, "jobs"))
	for _, k := range jobsObj.Keys() {
		v, _ := jobsObj.Get(k)
		m.jobs[k] = snapObjOf(v)
		m.jobOrder = append(m.jobOrder, k)
	}
	m.order = snapStrList(snapMust(snap, "order"))
	m.blocked = snapObjOf(snapMust(snap, "blocked"))
	m.rosterObj = objToOrdered(snapObjOf(snapMust(snap, "roster")))
	for _, v := range snapArrOf(snapMust(snap, "free")) {
		pair := snapArrOf(v)
		if len(pair) == 2 {
			m.free = append(m.free, [2]string{snapStrOf(pair[0]), snapStrOf(pair[1])})
		}
	}
	runningObj := snapObjOf(snapMust(snap, "running"))
	for _, k := range runningObj.Keys() {
		v, _ := runningObj.Get(k)
		pair := snapArrOf(v)
		if len(pair) == 2 {
			m.running[k] = [2]string{snapStrOf(pair[0]), snapStrOf(pair[1])}
			m.runningKeys = append(m.runningKeys, k)
		}
	}
	resultsObj := snapObjOf(snapMust(snap, "results"))
	for _, k := range resultsObj.Keys() {
		v, _ := resultsObj.Get(k)
		m.results[k] = snapObjOf(v)
		m.resultOrder = append(m.resultOrder, k)
	}
	for _, k := range snapStrList(snapMust(snap, "pending")) {
		m.pending[k] = true
		m.pendingOrder = append(m.pendingOrder, k)
	}
	priorityObj := snapObjOf(snapMust(snap, "priority"))
	for _, k := range priorityObj.Keys() {
		v, _ := priorityObj.Get(k)
		m.priority[k] = snapIntOf(v)
	}
	childrenObj := snapObjOf(snapMust(snap, "children"))
	for _, k := range childrenObj.Keys() {
		v, _ := childrenObj.Get(k)
		m.children[k] = snapStrList(v)
	}
	remainingObj := snapObjOf(snapMust(snap, "remaining"))
	for _, k := range remainingObj.Keys() {
		v, _ := remainingObj.Get(k)
		m.remaining[k] = snapIntOf(v)
	}
	for _, v := range snapArrOf(snapMust(snap, "ready")) {
		pair := snapArrOf(v)
		if len(pair) == 2 {
			m.ready = append(m.ready, [2]any{snapIntOf(pair[0]), snapStrOf(pair[1])})
		}
	}
	sort.SliceStable(m.ready, func(i, j int) bool { return m.less(m.ready[i], m.ready[j]) })
	if pausedV, ok := snap.Get("paused"); ok {
		if b, isBool := pausedV.(bool); isBool {
			m.paused = b
		}
	}
	m.approvals = snapStrList(snapMust(snap, "approvals"))
	for _, k := range snapStrList(snapMust(snap, "approved")) {
		m.approved[k] = true
	}
	uncertainObj := snapObjOf(snapMust(snap, "uncertain"))
	for _, k := range uncertainObj.Keys() {
		v, _ := uncertainObj.Get(k)
		m.uncertain[k] = snapObjOf(v)
		m.uncOrder = append(m.uncOrder, k)
	}
	m.retried = snapStrList(snapMust(snap, "retried"))
	usageObj := snapObjOf(snapMust(snap, "usage"))
	for _, k := range usageObj.Keys() {
		spent := map[string]int64{}
		v, _ := usageObj.Get(k)
		u := snapObjOf(v)
		for _, name := range u.Keys() {
			nv, _ := u.Get(name)
			spent[name] = int64(snapIntOf(nv))
		}
		m.usage[k] = spent
		m.usageOrder = append(m.usageOrder, k)
	}
	contractsObj := snapObjOf(snapMust(snap, "contracts"))
	for _, k := range contractsObj.Keys() {
		v, _ := contractsObj.Get(k)
		m.contracts[k] = snapObjOf(v)
	}
	return m, nil
}

func snapMust(snap *OObj, key string) any {
	v, _ := snap.Get(key)
	return v
}
