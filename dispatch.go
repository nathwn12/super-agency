package main

import (
	"bufio"
	"fmt"
	"os"
	"strings"
)

var budgetKeys = map[string]bool{"calls": true, "tokens": true}
var retryClasses = map[string]bool{"never": true, "read_only": true, "idempotent": true}

type mission struct {
	run          string
	jobOrder     []string
	jobs         map[string]*OObj
	order        []string
	blocked      *OObj
	rosterObj    Obj
	free         [][2]string
	freeHead     int
	running      map[string][2]string
	runningKeys  []string
	results      map[string]*OObj
	resultOrder  []string
	pending      map[string]bool
	pendingOrder []string
	priority     map[string]int
	children     map[string][]string
	remaining    map[string]int
	ready        [][2]any
	paused       bool
	approvals    []string
	approved     map[string]bool
	uncertain    map[string]*OObj
	uncOrder     []string
	retried      []string
	usage        map[string]map[string]int64
	usageOrder   []string
	contracts    map[string]*OObj
}

func objStr(o *OObj, k string) (string, bool) {
	v, ok := o.Get(k)
	if !ok {
		return "", false
	}
	s, ok := v.(string)
	return s, ok
}

func objInt(o *OObj, k string) (int64, string, bool) {
	v, ok := o.Get(k)
	if !ok {
		return 0, "", false
	}
	switch n := v.(type) {
	case int64:
		return n, "int", true
	case float64:
		return 0, "float", true
	case bool:
		return 0, "bool", true
	}
	return 0, "other", true
}

func validateContract(job *OObj) error {
	if v, ok := job.Get("retry"); ok {
		s, isStr := v.(string)
		if !isStr || !retryClasses[s] {
			return fmt.Errorf("retry must be never, read_only, or idempotent")
		}
	}
	if v, ok := job.Get("requires_approval"); ok {
		if _, isBool := v.(bool); !isBool {
			return fmt.Errorf("requires_approval must be a boolean")
		}
	}
	if v, ok := job.Get("budget"); ok && v != nil {
		b, isObj := v.(*OObj)
		if !isObj || b.Len() == 0 {
			return fmt.Errorf("budget keys must be a nonempty subset of calls/tokens")
		}
		for _, k := range b.Keys() {
			if !budgetKeys[k] {
				return fmt.Errorf("budget keys must be a nonempty subset of calls/tokens")
			}
			n, kind, _ := objInt(b, k)
			if kind != "int" || n <= 0 {
				return fmt.Errorf("budget values must be positive integers")
			}
		}
	}
	return nil
}

func strList(v any) ([]string, bool) {
	arr, ok := v.([]any)
	if !ok {
		return nil, false
	}
	out := []string{}
	for _, x := range arr {
		s, ok := x.(string)
		if !ok || strings.TrimSpace(s) == "" {
			return nil, false
		}
		out = append(out, s)
	}
	return out, true
}

func newMission(run string, jobs []*OObj, capacity int) (*mission, error) {
	m := &mission{run: run, jobs: map[string]*OObj{}, priority: map[string]int{}, children: map[string][]string{},
		remaining: map[string]int{}, ready: [][2]any{}, approved: map[string]bool{}, uncertain: map[string]*OObj{},
		running: map[string][2]string{}, pending: map[string]bool{}, blocked: newOObj(), results: map[string]*OObj{},
		usage: map[string]map[string]int64{}, contracts: map[string]*OObj{}}
	if len(jobs) == 0 {
		return nil, fmt.Errorf("empty or duplicate jobs")
	}
	graph := map[string][]string{}
	for _, job := range jobs {
		id, ok := objStr(job, "id")
		if !ok || id == "" {
			return nil, fmt.Errorf("empty or duplicate jobs")
		}
		if _, dup := m.jobs[id]; dup {
			return nil, fmt.Errorf("empty or duplicate jobs")
		}
		m.jobs[id] = job
		m.jobOrder = append(m.jobOrder, id)
		deps := []string{}
		if v, ok := job.Get("after"); ok && v != nil {
			list, ok := strList(v)
			if !ok {
				return nil, fmt.Errorf("after must be a list of nonempty job IDs")
			}
			deps = list
		}
		graph[id] = deps
	}
	for _, key := range m.jobOrder {
		job := m.jobs[key]
		task, _ := objStr(job, "task")
		chk, _ := objStr(job, "check")
		if strings.TrimSpace(task) == "" || strings.TrimSpace(chk) == "" {
			return nil, fmt.Errorf("missing task or acceptance check")
		}
		if err := validateContract(job); err != nil {
			return nil, err
		}
		if v, ok := job.Get("writes"); ok && v != nil {
			if _, ok := strList(v); !ok {
				return nil, fmt.Errorf("writes must be a list of nonempty shared domain names")
			}
		}
		for _, dep := range graph[key] {
			if _, ok := m.jobs[dep]; !ok {
				return nil, fmt.Errorf("missing prerequisite")
			}
		}
	}
	order, err := staticOrder(m.jobOrder, graph)
	if err != nil {
		return nil, err
	}
	m.order = order
	rosterObj, err := roster(len(jobs), run, capacity)
	if err != nil {
		return nil, err
	}
	m.rosterObj = rosterObj
	for _, kv := range rosterObj {
		if kv.K != "teams" {
			continue
		}
		for _, team := range kv.V.(Obj) {
			for _, seatAny := range team.V.(Arr) {
				m.free = append(m.free, [2]string{team.K, seatAny.(string)})
			}
		}
	}
	for i, key := range m.jobOrder {
		m.priority[key] = i
		m.addPending(key)
	}
	for _, key := range m.jobOrder {
		deps := graph[key]
		m.remaining[key] = len(deps)
		if len(deps) == 0 {
			m.pushReady(m.priority[key], key)
		}
		for _, dep := range deps {
			m.children[dep] = append(m.children[dep], key)
		}
	}
	for _, key := range m.jobOrder {
		job := m.jobs[key]
		c := newOObj()
		if v, ok := job.Get("retry"); ok {
			c.Set("retry", v)
		} else {
			c.Set("retry", nil)
		}
		approved := false
		if v, ok := job.Get("requires_approval"); ok {
			if b, isBool := v.(bool); isBool {
				approved = b
			}
		}
		c.Set("requires_approval", approved)
		if v, ok := job.Get("budget"); ok {
			c.Set("budget", v)
		} else {
			c.Set("budget", nil)
		}
		m.contracts[key] = c
	}
	return m, nil
}

func staticOrder(jobOrder []string, graph map[string][]string) ([]string, error) {
	nodeInfo := map[string]bool{}
	order := []string{}
	successors := map[string][]string{}
	npred := map[string]int{}
	seenPred := map[string]map[string]bool{}
	add := func(node string, preds []string) {
		if _, ok := nodeInfo[node]; !ok {
			nodeInfo[node] = true
			order = append(order, node)
		}
		for _, pred := range preds {
			npred[node]++
			if _, ok := seenPred[node]; !ok {
				seenPred[node] = map[string]bool{}
			}
			if _, ok := nodeInfo[pred]; !ok {
				nodeInfo[pred] = true
				order = append(order, pred)
				successors[pred] = append(successors[pred], node)
				if !seenPred[node][pred] {
					seenPred[node][pred] = true
				}
				continue
			}
			if containsStr(successors[pred], node) {
				npred[node]--
				continue
			}
			successors[pred] = append(successors[pred], node)
		}
	}
	for _, key := range jobOrder {
		add(key, graph[key])
	}
	ready := []string{}
	for _, n := range order {
		if npred[n] == 0 {
			ready = append(ready, n)
		}
	}
	result := []string{}
	done := map[string]bool{}
	steps := 0
	for len(result) < len(order) {
		if len(ready) == 0 {
			return nil, fmt.Errorf("nodes are in a cycle")
		}
		group := ready
		ready = nil
		for _, n := range group {
			done[n] = true
			result = append(result, n)
		}
		for _, n := range group {
			for _, succ := range successors[n] {
				npred[succ]--
				if npred[succ] == 0 {
					ready = append(ready, succ)
				}
			}
		}
		steps++
		if steps > len(order)+2 {
			return nil, fmt.Errorf("nodes are in a cycle")
		}
	}
	return result, nil
}

func (m *mission) less(a, b [2]any) bool {
	pa, pb := a[0].(int), b[0].(int)
	if pa != pb {
		return pa < pb
	}
	return a[1].(string) < b[1].(string)
}

func (m *mission) pushReady(p int, key string) {
	m.ready = append(m.ready, [2]any{p, key})
	for i := len(m.ready) - 1; i > 0; i-- {
		if m.less(m.ready[i], m.ready[i-1]) {
			m.ready[i], m.ready[i-1] = m.ready[i-1], m.ready[i]
		} else {
			break
		}
	}
}

func (m *mission) popReady() (int, string) {
	top := m.ready[0]
	m.ready = m.ready[1:]
	return top[0].(int), top[1].(string)
}

func (m *mission) resources(key string) []string {
	job := m.jobs[key]
	out := []string{}
	v, ok := job.Get("writes")
	if !ok || v == nil {
		return out
	}
	arr, ok := v.([]any)
	if !ok {
		return out
	}
	for _, x := range arr {
		s := strings.TrimSpace(strings.ToLower(x.(string)))
		s = strings.ReplaceAll(s, "\\", "/")
		out = append(out, s)
	}
	return out
}

func (m *mission) blockDependents() {
	for _, child := range m.order {
		if _, ok := m.results[child]; ok {
			continue
		}
		deps := []string{}
		if v, ok := m.jobs[child].Get("after"); ok && v != nil {
			deps, _ = strList(v)
		}
		for _, dep := range deps {
			if r, ok := m.results[dep]; ok {
				state, _ := objStr(r, "state")
				if state != "passed" {
					m.blocked.Set(child, dep)
					res := newOObj()
					res.Set("state", "blocked")
					res.Set("terminal", true)
					res.Set("cause", dep)
					m.setResult(child, res)
					break
				}
			}
		}
	}
	for _, child := range m.blocked.Keys() {
		m.delPending(child)
	}
}

func (m *mission) charge(key string, event *OObj) (bool, error) {
	v, ok := event.Get("usage")
	if !ok || v == nil {
		return false, nil
	}
	u, isObj := v.(*OObj)
	if !isObj {
		return false, fmt.Errorf("usage keys must be a subset of calls/tokens")
	}
	for _, k := range u.Keys() {
		if !budgetKeys[k] {
			return false, fmt.Errorf("usage keys must be a subset of calls/tokens")
		}
	}
	spent, ok := m.usage[key]
	if !ok {
		spent = map[string]int64{}
		m.usage[key] = spent
		m.usageOrder = append(m.usageOrder, key)
	}
	for _, name := range u.Keys() {
		raw, _ := u.Get(name)
		n, isInt := raw.(int64)
		if !isInt || n < 0 {
			return false, fmt.Errorf("usage values must be nonnegative integers")
		}
		spent[name] += n
	}
	budget, _ := m.contracts[key].Get("budget")
	if b, ok := budget.(*OObj); ok {
		for _, name := range b.Keys() {
			limit, _, _ := objInt(b, name)
			if spent[name] > limit {
				return true, nil
			}
		}
	}
	return false, nil
}

func (m *mission) popRunning(key string) ([2]string, bool) {
	seat, ok := m.running[key]
	if ok {
		delete(m.running, key)
		for i, k := range m.runningKeys {
			if k == key {
				m.runningKeys = append(m.runningKeys[:i], m.runningKeys[i+1:]...)
				break
			}
		}
	}
	return seat, ok
}

func (m *mission) advance(event *OObj) (*OObj, error) {
	if event != nil {
		stateV, ok := event.Get("state")
		if !ok {
			return nil, fmt.Errorf("KeyError: 'state'")
		}
		state, isStr := stateV.(string)
		if !isStr {
			return nil, fmt.Errorf("invalid event")
		}
		idv, _ := objStr(event, "id")
		switch state {
		case "pause", "resume":
			m.paused = state == "pause"
		case "approved":
			found := false
			for _, k := range m.approvals {
				if k == idv {
					found = true
				}
			}
			ev, _ := objStr(event, "evidence")
			if !found || strings.TrimSpace(ev) == "" {
				return nil, fmt.Errorf("approval needs a parked job and evidence")
			}
			next := []string{}
			for _, k := range m.approvals {
				if k != idv {
					next = append(next, k)
				}
			}
			m.approvals = next
			m.approved[idv] = true
			m.pushReady(m.priority[idv], idv)
		case "rejected":
			term, _ := event.Get("terminal")
			ev, _ := objStr(event, "evidence")
			if b, isBool := term.(bool); !isBool || !b || strings.TrimSpace(ev) == "" {
				return nil, fmt.Errorf("require confirmed termination and evidence")
			}
			found := false
			for _, k := range m.approvals {
				if k == idv {
					found = true
				}
			}
			if !found {
				return nil, fmt.Errorf("job is not waiting for approval")
			}
			next := []string{}
			for _, k := range m.approvals {
				if k != idv {
					next = append(next, k)
				}
			}
			m.approvals = next
			res := newOObj()
			for _, k := range event.Keys() {
				v, _ := event.Get(k)
				res.Set(k, v)
			}
			res.Set("state", "failed")
			res.Set("cause", "approval_rejected")
			m.setResult(idv, res)
			m.blockDependents()
		case "uncertain_resolved":
			outcomeV, _ := event.Get("outcome")
			outcome, _ := outcomeV.(string)
			ev, _ := objStr(event, "evidence")
			if _, ok := m.uncertain[idv]; !ok || (outcome != "happened" && outcome != "did_not_happen") || strings.TrimSpace(ev) == "" {
				return nil, fmt.Errorf("verdict needs an uncertain job, outcome and evidence")
			}
			delete(m.uncertain, idv)
			nextOrder := []string{}
			for _, k := range m.uncOrder {
				if k != idv {
					nextOrder = append(nextOrder, k)
				}
			}
			m.uncOrder = nextOrder
			if outcome == "did_not_happen" {
				m.addPending(idv)
				m.pushReady(m.priority[idv], idv)
			} else {
				res := newOObj()
				for _, k := range event.Keys() {
					v, _ := event.Get(k)
					res.Set(k, v)
				}
				res.Set("state", "failed")
				res.Set("cause", "uncertain_happened")
				m.setResult(idv, res)
				m.blockDependents()
			}
		case "passed", "failed", "cancelled":
			term, _ := event.Get("terminal")
			ev, _ := objStr(event, "evidence")
			if b, isBool := term.(bool); !isBool || !b || strings.TrimSpace(ev) == "" {
				return nil, fmt.Errorf("require confirmed termination and evidence")
			}
			if _, ok := m.running[idv]; !ok {
				return nil, fmt.Errorf("unassigned or duplicate receipt")
			}
			exceeded, err := m.charge(idv, event)
			if err != nil {
				return nil, err
			}
			seat, _ := m.popRunning(idv)
			m.free = append(m.free, seat)
			res := newOObj()
			for _, k := range event.Keys() {
				v, _ := event.Get(k)
				res.Set(k, v)
			}
			if exceeded {
				res.Set("state", "failed")
				res.Set("cause", "budget_exceeded")
			}
			m.setResult(idv, res)
			if state2, _ := objStr(res, "state"); state2 == "passed" {
				for _, child := range m.children[idv] {
					m.remaining[child]--
					if m.remaining[child] == 0 && m.pending[child] {
						m.pushReady(m.priority[child], child)
					}
				}
			} else {
				m.blockDependents()
			}
		case "unknown":
			if _, ok := m.running[idv]; !ok {
				return nil, fmt.Errorf("invalid event")
			}
			if _, err := m.charge(idv, event); err != nil {
				return nil, err
			}
			retry, _ := objStr(m.contracts[idv], "retry")
			switch retry {
			case "never":
				seat, _ := m.popRunning(idv)
				m.free = append(m.free, seat)
				u := newOObj()
				u.Set("retry", retry)
				u.Set("seat", Arr{seat[0], seat[1]})
				ev, _ := objStr(event, "evidence")
				u.Set("evidence", ev)
				m.uncertain[idv] = u
				m.uncOrder = append(m.uncOrder, idv)
			case "read_only", "idempotent":
				seat, _ := m.popRunning(idv)
				m.free = append(m.free, seat)
				m.retried = append(m.retried, idv)
				m.addPending(idv)
				m.pushReady(m.priority[idv], idv)
			default:
			}
		default:
			return nil, fmt.Errorf("invalid event")
		}
	}
	assign := Arr{}
	owned := []string{}
	for _, key := range m.runningKeys {
		for _, r := range m.resources(key) {
			if !containsStr(owned, r) {
				owned = append(owned, r)
			}
		}
	}
	type deferred struct {
		p   int
		key string
	}
	deferredList := []deferred{}
	for len(m.ready) > 0 && !m.paused && m.freeHead < len(m.free) {
		p, key := m.popReady()
		job := m.jobs[key]
		needApproval := false
		if v, ok := job.Get("requires_approval"); ok {
			if b, isBool := v.(bool); isBool {
				needApproval = b
			}
		}
		if needApproval && !m.approved[key] {
			found := false
			for _, k := range m.approvals {
				if k == key {
					found = true
				}
			}
			if !found {
				m.approvals = append(m.approvals, key)
			}
			continue
		}
		resources := m.resources(key)
		conflict := false
		for _, r := range resources {
			if containsStr(owned, r) {
				conflict = true
			}
		}
		if conflict {
			deferredList = append(deferredList, deferred{p, key})
			continue
		}
		task, _ := objStr(job, "task")
		cands := Arr{}
		for _, mt := range route(task) {
			cands = append(cands, mt.path)
		}
		seat := m.free[m.freeHead]
		m.freeHead++
		m.running[key] = seat
		m.runningKeys = append(m.runningKeys, key)
		m.delPending(key)
		for _, r := range resources {
			if !containsStr(owned, r) {
				owned = append(owned, r)
			}
		}
		row := newOObj()
		for _, k := range job.Keys() {
			v, _ := job.Get(k)
			row.Set(k, v)
		}
		row.Set("manager", seat[0])
		row.Set("seat", seat[1])
		row.Set("candidates", cands)
		assign = append(assign, row)
	}
	for _, d := range deferredList {
		m.pushReady(d.p, d.key)
	}
	out := newOObj()
	out.Set("assign", assign)
	out.Set("active", strArr(m.runningKeys))
	waiting := []string{}
	for _, k := range m.pendingOrder {
		if m.pending[k] {
			waiting = append(waiting, k)
		}
	}
	out.Set("waiting", strArr(waiting))
	settled := len(m.pending) == 0 && len(m.running) == 0 && len(m.approvals) == 0 && len(m.uncertain) == 0
	out.Set("settled", settled)
	out.Set("blocked", m.blocked)
	complete := len(m.results) == len(m.jobs)
	if complete {
		for _, r := range m.results {
			if s, _ := objStr(r, "state"); s != "passed" {
				complete = false
			}
		}
	}
	out.Set("paused", m.paused)
	out.Set("complete", complete)
	out.Set("approvals", strArr(m.approvals))
	out.Set("uncertain", strArr(m.uncOrder))
	out.Set("retried", strArr(m.retried))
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
	out.Set("usage", usage)
	return out, nil
}

func strArr(in []string) []any {
	out := make([]any, len(in))
	for i, s := range in {
		out[i] = s
	}
	return out
}

func cmdDispatch(args []string) int {
	storePath := ""
	if len(args) > 1 && args[1] == "--store" {
		if len(args) != 3 {
			errln("usage: dispatch.py [--store PATH]")
			return 1
		}
		storePath = args[2]
	} else if len(args) > 1 {
		errln("usage: dispatch.py [--store PATH]")
		return 1
	}
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 64*1024), 64*1024*1024)
	if !sc.Scan() {
		errln("EOFError: EOF when reading a line")
		return 1
	}
	firstRaw := sc.Text()
	firstAny, err := parseOrderedJSON([]byte(firstRaw))
	if err != nil {
		errln(jsonDecodeLine([]byte(firstRaw)))
		return 1
	}
	payload, ok := firstAny.(*OObj)
	if !ok {
		errln("ValueError: expected a JSON object")
		return 1
	}
	runV, ok := payload.Get("run")
	if !ok {
		errln("KeyError: 'run'")
		return 1
	}
	run, isStr := runV.(string)
	if !isStr {
		errln("TypeError: expected a string run ID")
		return 1
	}
	var store *missionStore
	if storePath != "" {
		st, err := openMissionStore(storePath)
		if err != nil {
			errln(err.Error())
			return 1
		}
		store = st
		defer store.close()
	}
	payloadText := dumpsJSON(payload, true)
	var m *mission
	if store != nil && store.has(run) {
		storedPayload, storedSnap, _, err := store.load(run)
		if err != nil {
			errln(err.Error())
			return 1
		}
		prevAny, err := parseOrderedJSON([]byte(storedPayload))
		if err != nil {
			errln(err.Error())
			return 1
		}
		snapAny, err := parseOrderedJSON([]byte(storedSnap))
		if err != nil {
			errln(err.Error())
			return 1
		}
		prevObj, prevOK := prevAny.(*OObj)
		snapObjv, snapOK := snapAny.(*OObj)
		if !prevOK || !snapOK {
			errln("ValueError: corrupt dispatch store checkpoint")
			return 1
		}
		if dumpsSortedJSON(prevObj) != dumpsSortedJSON(payload) {
			errln("stored mission differs from submitted payload")
			return 1
		}
		m, err = restoreMission(prevObj, snapObjv)
		if err != nil {
			errln(err.Error())
			return 1
		}
		out, err := m.advance(nil)
		if err != nil {
			errln(err.Error())
			return 1
		}
		out.Set("roster", m.rosterObj)
		out.Set("resumed", true)
		outln(dumpsJSON(out, true))
	} else {
		jobsAny, ok := payload.Get("jobs")
		if !ok {
			errln("TypeError: Mission.__init__() missing 1 required positional argument: 'jobs'")
			return 1
		}
		jobsArr, ok := jobsAny.([]any)
		if !ok {
			errln("ValueError: empty or duplicate jobs")
			return 1
		}
		jobs := []*OObj{}
		for _, j := range jobsArr {
			jo, ok := j.(*OObj)
			if !ok {
				errln("ValueError: jobs must be objects")
				return 1
			}
			jobs = append(jobs, jo)
		}
		m, err = newMission(run, jobs, 30)
		if err != nil {
			errln(err.Error())
			return 1
		}
		out, err := m.advance(nil)
		if err != nil {
			errln(err.Error())
			return 1
		}
		if store != nil {
			submitEvent := newOObj()
			submitEvent.Set("state", "submit")
			if _, err := store.save(run, payloadText, dumpsJSON(m.snapshot(), true), dumpsJSON(submitEvent, true)); err != nil {
				errln(err.Error())
				return 1
			}
		}
		out.Set("roster", m.rosterObj)
		outln(dumpsJSON(out, true))
	}
	for sc.Scan() {
		line := sc.Text()
		if strings.TrimSpace(line) == "" {
			continue
		}
		evAny, err := parseOrderedJSON([]byte(line))
		if err != nil {
			errln(jsonDecodeLine([]byte(line)))
			return 1
		}
		ev, ok := evAny.(*OObj)
		if !ok {
			errln("ValueError: events must be objects")
			return 1
		}
		res, err := m.advance(ev)
		if err != nil {
			errln(err.Error())
			return 1
		}
		if store != nil {
			if _, err := store.save(run, payloadText, dumpsJSON(m.snapshot(), true), dumpsJSON(ev, true)); err != nil {
				errln(err.Error())
				return 1
			}
		}
		outln(dumpsJSON(res, true))
	}
	return 0
}
