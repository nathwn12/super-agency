package main

import (
	"fmt"
	"sort"
	"strings"
	"unicode"
)

var shelfHints = []struct {
	shelf string
	words map[string]bool
}{
	{"principles", wordSet("principle principles rule rules invariant invariants value values belief axiom")},
	{"decisions", wordSet("decision decisions decide decided choice choices choose chose tradeoff tradeoffs rationale adr")},
	{"lessons", wordSet("lesson lessons learned mistake mistakes failure failures incident postmortem retrospective pitfall pitfalls")},
	{"patterns", wordSet("pattern patterns approach approaches practice practices template templates convention conventions architecture workflow")},
}

var captureVerbs = wordSet("save saves saving capture captures capturing remember remembering record recording store storing persist persisting jot jotting")

var stopWords = wordSet(`a about also am an and are as at be been being but by can could did do does down for from he her here him his
how i if in into is it its just may me might must my no not of off on or our out over please she should shall than that the their them then
there these they this those through to too under up us use used using very was we were what when where which who whom why will with would yes
you your`)

var intentWords = func() map[string]bool {
	m := map[string]bool{}
	for w := range captureVerbs {
		m[w] = true
	}
	for _, h := range shelfHints {
		for w := range h.words {
			m[w] = true
		}
	}
	return m
}()

func wordSet(s string) map[string]bool {
	m := map[string]bool{}
	for _, w := range strings.Fields(s) {
		m[w] = true
	}
	return m
}

func queryTerms(q string) []string {
	out := []string{}
	var b strings.Builder
	flush := func() {
		if b.Len() > 0 {
			out = append(out, b.String())
			b.Reset()
		}
	}
	for _, r := range strings.ToLower(q) {
		if (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') {
			b.WriteRune(r)
		} else {
			flush()
		}
	}
	flush()
	return out
}

func contentTerms(q string) []string {
	terms := []string{}
	for _, t := range queryTerms(q) {
		if len([]rune(t)) < 2 || stopWords[t] || intentWords[t] {
			continue
		}
		if !containsStr(terms, t) {
			terms = append(terms, t)
		}
	}
	return terms
}

func shelfForQuery(q string) any {
	tokens := map[string]bool{}
	for _, t := range queryTerms(q) {
		tokens[t] = true
	}
	for t := range tokens {
		if captureVerbs[t] {
			return "intake/01-capture"
		}
	}
	best := ""
	bestScore := 0
	for _, h := range shelfHints {
		score := 0
		for t := range tokens {
			if h.words[t] {
				score++
			}
		}
		if score > bestScore {
			best = h.shelf
			bestScore = score
		}
	}
	if best == "" {
		return nil
	}
	return "knowledge/" + best
}

func tokenMatch(term string, hay []string) bool {
	for _, tok := range hay {
		if tok == term {
			return true
		}
		if len([]rune(term)) >= 4 && strings.HasPrefix(tok, term) {
			return true
		}
		if len([]rune(tok)) >= 4 && strings.HasPrefix(term, tok) {
			return true
		}
	}
	return false
}

func matchesAll(terms, hay []string) bool {
	if len(terms) == 0 {
		return false
	}
	for _, t := range terms {
		if !tokenMatch(t, hay) {
			return false
		}
	}
	return true
}

func playbookRows(profile, query string) Arr {
	rows := catalogRows(profile, "")
	q := strings.ToLower(strings.TrimLeft(strings.TrimSpace(query), "/"))
	if q != "" {
		exact := []catalogRow{}
		seen := map[string]bool{}
		for _, r := range rows {
			k := strings.ToLower(r.key)
			parts := strings.Split(k, "/")
			short := parts[len(parts)-1]
			if (q == k || q == short) && !seen[r.key] {
				seen[r.key] = true
				exact = append(exact, r)
			}
		}
		if len(exact) > 0 {
			sort.SliceStable(exact, func(i, j int) bool { return exact[i].key < exact[j].key })
			if len(exact) > 10 {
				exact = exact[:10]
			}
			return rowArr(exact)
		}
	}
	terms := contentTerms(query)
	if len(terms) == 0 {
		return Arr{}
	}
	scored := []catalogRow{}
	for _, r := range rows {
		hay := queryTerms(r.key + " " + r.desc)
		if matchesAll(terms, hay) {
			scored = append(scored, r)
		}
	}
	sort.SliceStable(scored, func(i, j int) bool { return scored[i].key < scored[j].key })
	if len(scored) > 5 {
		scored = scored[:5]
	}
	return rowArr(scored)
}

func rowArr(rows []catalogRow) Arr {
	out := Arr{}
	for _, r := range rows {
		out = append(out, Obj{{"id", r.key}, {"description", r.desc}, {"mode", r.mode}, {"path", r.rel}})
	}
	return out
}

func metaValue(meta map[string]string, key string) any {
	if v, ok := meta[key]; ok {
		return v
	}
	return nil
}

func cmdRecall(profile, query string) int {
	if len([]rune(query)) > maxQueryChars || controlRe.MatchString(query) {
		errln("ERROR: query is empty, too long, or has control characters")
		return 2
	}
	if len(queryTerms(query)) == 0 {
		errln("ERROR: query needs at least one word")
		return 2
	}
	records, _ := analyze(profile)
	qcf := strings.ToLower(strings.TrimLeft(strings.TrimSpace(query), "/"))
	verified := []*krecord{}
	for _, rec := range records {
		if len(rec.errs) == 0 && rec.meta["status"] == "verified" {
			verified = append(verified, rec)
		}
	}
	chosen := []*krecord{}
	for _, rec := range verified {
		if strings.ToLower(rec.meta["id"]) == qcf {
			chosen = append(chosen, rec)
		}
	}
	if len(chosen) > 0 {
		sort.SliceStable(chosen, func(i, j int) bool { return chosen[i].meta["id"] < chosen[j].meta["id"] })
	} else {
		cterms := contentTerms(query)
		if len(cterms) > 0 {
			type pair struct {
				id  string
				rec *krecord
			}
			scored := []pair{}
			for _, rec := range verified {
				idv := rec.meta["id"]
				hay := queryTerms(idv + " " + rec.meta["description"] + " " + rec.meta["evidence"] + " " + rec.body)
				if matchesAll(cterms, hay) {
					scored = append(scored, pair{idv, rec})
				}
			}
			sort.SliceStable(scored, func(i, j int) bool { return scored[i].id < scored[j].id })
			for _, p := range scored {
				chosen = append(chosen, p.rec)
			}
		}
	}
	if len(chosen) > 10 {
		chosen = chosen[:10]
	}
	outRecords := Arr{}
	for _, rec := range chosen {
		m := rec.meta
		outRecords = append(outRecords, Obj{
			{"id", metaValue(m, "id")},
			{"type", metaValue(m, "type")},
			{"scope", metaValue(m, "scope")},
			{"status", metaValue(m, "status")},
			{"evidence", metaValue(m, "evidence")},
			{"last_verified", metaValue(m, "last_verified")},
			{"supersedes", metaValue(m, "supersedes")},
			{"description", metaValue(m, "description")},
			{"source", metaValue(m, "source")},
			{"provenance", metaValue(m, "provenance")},
			{"path", rec.rel},
		})
	}
	playbooks := playbookRows(profile, query)
	out := Obj{
		{"query", query},
		{"shelf", shelfForQuery(query)},
		{"records", outRecords},
		{"playbooks", playbooks},
		{"note", "Read-only. Records are verified only. Playbook rows are discovery, not activation."},
	}
	toStdout(prettyJSON(out) + lineBreak())
	return 0
}

func cmdValidate(profile, query string, haveQuery bool) int {
	if haveQuery {
		errln("Usage: knowledge.py route \"query\" | check | capture <slug> | promote <record-id>")
		return 2
	}
	records, errs := analyze(profile)
	unique := sortedUniqueErrs(errs)
	for _, e := range unique {
		outln("ERROR " + e.rel + ": " + e.msg)
	}
	if len(unique) > 0 {
		outln(fmt.Sprintf("FAILED: %d error(s)", len(unique)))
		return 1
	}
	outln(fmt.Sprintf("OK: %d record(s) valid", len(records)))
	return 0
}

func lineBreak() string { return string(rune(10)) }

var _ = unicode.IsLetter
