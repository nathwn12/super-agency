package main

import (
	"crypto/sha256"
	"embed"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"io/fs"
	"math"
	"path"
	"regexp"
	"sort"
	"strings"
	"sync"
	"unicode"
	"unicode/utf8"
)

//go:embed agency-index.json divisions.json academic design engineering finance game-development gis healthcare marketing paid-media product project-management research sales security spatial-computing specialized support testing
var embedded embed.FS

type entry struct {
	path, name    string
	title, detail map[string]bool
	digest        string
}
type match struct {
	score  float64
	path   string
	name   string
	digest string
	exact  bool
}

var (
	catOnce          sync.Once
	indexRows        [][]string
	embeddedIndexTxt string
	catEntries       []*entry
	catWeights       map[string]float64
	exactMap         map[string][]*entry
	postings         map[string][]*entry
	stopTerms        = map[string]bool{}
	auditRe          = regexp.MustCompile("(?i)\\baudit\\b")
)

func init() {
	for _, w := range strings.Fields("a an the to of for by and with in on my this from build make use review help me") {
		stopTerms[w] = true
	}
}

func casefold(s string) string { return strings.ToLower(s) }

func terms(s string) map[string]bool {
	out := map[string]bool{}
	var b strings.Builder
	flush := func() {
		if b.Len() > 0 {
			w := b.String()
			if !stopTerms[w] {
				out[w] = true
			}
			b.Reset()
		}
	}
	for _, r := range casefold(s) {
		if r != '_' && (unicode.IsLetter(r) || unicode.IsNumber(r)) {
			b.WriteRune(r)
		} else {
			flush()
		}
	}
	flush()
	return out
}

func sourceText(raw []byte) string {
	s := strings.TrimPrefix(string(raw), "\ufeff")
	s = strings.ReplaceAll(s, "\r\n", "\n")
	return strings.ReplaceAll(s, "\r", "\n")
}

func stem(p string) string {
	base := path.Base(p)
	return strings.TrimSuffix(base, path.Ext(base))
}

func loadCatalog() {
	catOnce.Do(func() {
		raw, err := embedded.ReadFile("agency-index.json")
		if err != nil {
			panic(err)
		}
		embeddedIndexTxt = sourceText(raw)
		if err := json.Unmarshal([]byte(embeddedIndexTxt), &indexRows); err != nil {
			panic(err)
		}
		counts := map[string]int{}
		for _, row := range indexRows {
			p, name, desc, digest := row[0], row[1], row[2], row[3]
			title := terms(name + " " + stem(p))
			detail := terms(desc)
			union := map[string]bool{}
			for t := range title {
				union[t] = true
			}
			for t := range detail {
				union[t] = true
			}
			for t := range union {
				counts[t]++
			}
			catEntries = append(catEntries, &entry{p, name, title, detail, digest})
		}
		catWeights = map[string]float64{}
		for t, n := range counts {
			catWeights[t] = math.Log((1 + float64(len(indexRows))) / float64(n))
		}
		exactMap = map[string][]*entry{}
		postings = map[string][]*entry{}
		for _, e := range catEntries {
			aliases := []string{e.path, e.name}
			if len(e.path) >= 3 {
				aliases = append(aliases, e.path[:len(e.path)-3])
			}
			for _, a := range aliases {
				k := casefold(a)
				exactMap[k] = append(exactMap[k], e)
			}
			for t := range e.title {
				postings[t] = append(postings[t], e)
			}
			for t := range e.detail {
				if !e.title[t] {
					postings[t] = append(postings[t], e)
				}
			}
		}
	})
}

func route(query string) []match {
	loadCatalog()
	orig := query
	mod := query
	if strings.Contains(strings.ToLower(query), "accessibility") && !strings.Contains(query, "508") {
		mod = auditRe.ReplaceAllString(query, "auditor")
	}
	q := terms(mod)
	if list, ok := exactMap[casefold(orig)]; ok {
		out := make([]match, 0, len(list))
		for _, e := range list {
			out = append(out, match{score: 1000, path: e.path, name: e.name, digest: e.digest, exact: true})
		}
		return out
	}
	cands := map[string]*entry{}
	for t := range q {
		for _, e := range postings[t] {
			cands[e.path] = e
		}
	}
	ranked := []match{}
	for _, e := range cands {
		hits := []string{}
		for t := range q {
			if e.title[t] || e.detail[t] {
				hits = append(hits, t)
			}
		}
		if len(hits) == 0 {
			continue
		}
		sort.Strings(hits)
		sum := 0.0
		for _, t := range hits {
			if e.title[t] {
				sum += catWeights[t] * 4
			} else {
				sum += catWeights[t]
			}
		}
		ranked = append(ranked, match{score: round3(sum), path: e.path, name: e.name, digest: e.digest})
	}
	sort.Slice(ranked, func(i, j int) bool {
		if ranked[i].score != ranked[j].score {
			return ranked[i].score > ranked[j].score
		}
		return ranked[i].path < ranked[j].path
	})
	if len(ranked) > 3 {
		ranked = ranked[:3]
	}
	return ranked
}

func ambiguous(m []match) bool {
	return len(m) > 1 && m[0].score == m[1].score
}

func readSource(p, digest string) (string, error) {
	if path.Clean(p) != p || strings.HasPrefix(p, "/") || strings.Contains(p, "\\") || strings.HasPrefix(p, "../") || p == ".." {
		return "", fmt.Errorf("Invalid source path")
	}
	raw, err := embedded.ReadFile(p)
	if err != nil {
		return "", fmt.Errorf("Invalid source path")
	}
	text := sourceText(raw)
	h := sha256.Sum256([]byte(text))
	if hex.EncodeToString(h[:]) != digest {
		return "", fmt.Errorf("Source changed. Review and rebuild the index.")
	}
	return text, nil
}

func runeLen(s string) int { return utf8.RuneCountInString(s) }

func truncRunes(s string, n int) string {
	if n < 0 {
		n = 0
	}
	r := []rune(s)
	if len(r) <= n {
		return s
	}
	return string(r[:n])
}

func pySplitLines(s string) []string {
	if s == "" {
		return []string{}
	}
	var out []string
	var b strings.Builder
	rs := []rune(s)
	for i := 0; i < len(rs); i++ {
		r := rs[i]
		br := r == '\n' || r == '\r' || r == '\v' || r == '\f' || r == 0x1c || r == 0x1d || r == 0x1e || r == 0x85 || r == 0x2028 || r == 0x2029
		if br {
			out = append(out, b.String())
			b.Reset()
			if r == '\r' && i+1 < len(rs) && rs[i+1] == '\n' {
				i++
			}
			continue
		}
		b.WriteRune(r)
	}
	if b.Len() > 0 {
		out = append(out, b.String())
	}
	return out
}

var (
	briefFenceRe = regexp.MustCompile("^ {0,3}(~{3,}|\\x60{3,})(.*)$")
	headingHeur  = regexp.MustCompile("critical|rules|verification|success|evidence")
	listRe       = regexp.MustCompile("^(?:[-*]|[0-9]+\\.) ")
)

func brief(text, query string, limit int) string {
	q := terms(query)
	type cand struct {
		p int
		i int
		s string
	}
	var lines []cand
	heading := ""
	fence := ""
	var prose []string
	parts := strings.SplitN(text, "---", 3)
	body := ""
	if len(parts) >= 3 {
		body = parts[2]
	}
	for i, line := range pySplitLines(body) {
		marker := briefFenceRe.FindStringSubmatch(line)
		if fence != "" {
			if marker != nil && strings.HasPrefix(marker[1], fence) && strings.TrimSpace(marker[2]) == "" {
				fence = ""
			}
			continue
		}
		if marker != nil {
			fence = marker[1]
			continue
		}
		prose = append(prose, line)
		if strings.HasPrefix(line, "#") {
			heading = strings.ToLower(line)
		} else if listRe.MatchString(line) {
			cnt := 0
			for t := range terms(line) {
				if q[t] {
					cnt++
				}
			}
			p := 3 * cnt
			if headingHeur.MatchString(heading) {
				p += 2
			}
			lines = append(lines, cand{p, i, line})
		}
	}
	sort.SliceStable(lines, func(a, b int) bool {
		if lines[a].p != lines[b].p {
			return lines[a].p > lines[b].p
		}
		if lines[a].i != lines[b].i {
			return lines[a].i < lines[b].i
		}
		return lines[a].s < lines[b].s
	})
	type sel struct {
		i int
		s string
	}
	var chosen []sel
	for _, c := range lines {
		if runeLen(c.s)+1 <= limit {
			chosen = append(chosen, sel{c.i, c.s})
			limit -= runeLen(c.s) + 1
		}
	}
	if len(chosen) > 0 {
		sort.SliceStable(chosen, func(a, b int) bool { return chosen[a].i < chosen[b].i })
		out := make([]string, len(chosen))
		for i, c := range chosen {
			out[i] = c.s
		}
		return strings.Join(out, "\n")
	}
	return truncRunes(strings.TrimSpace(strings.Join(prose, "\n")), limit)
}

func embeddedFiles(dir string) []string {
	var out []string
	fs.WalkDir(embedded, dir, func(p string, d fs.DirEntry, err error) error {
		if err == nil && !d.IsDir() && strings.HasSuffix(p, ".md") {
			out = append(out, p)
		}
		return nil
	})
	sort.Strings(out)
	return out
}

var fieldReCache = map[string]*regexp.Regexp{}

func frontField(header, key string) (string, bool) {
	re := fieldReCache[key]
	if re == nil {
		re = regexp.MustCompile("(?m)^" + key + ":[ \\t]*")
		fieldReCache[key] = re
	}
	loc := re.FindStringIndex(header)
	if loc == nil {
		return "", false
	}
	e := loc[1]
	n := len(header)
	lineEnd := e
	for lineEnd < n && header[lineEnd] != '\n' {
		lineEnd++
	}
	val := header[e:lineEnd]
	i := lineEnd
	for i < n {
		if header[i] != '\n' {
			break
		}
		i++
		if i < n && (header[i] == ' ' || header[i] == '\t') {
			j := i
			for j < n && header[j] != '\n' {
				j++
			}
			val += "\n" + header[i:j]
			i = j
			continue
		}
		if i < n && header[i] == '\n' {
			val += "\n"
			continue
		}
		break
	}
	val = strings.Trim(val, " >|-'\"\n")
	return strings.Join(strings.Fields(val), " "), true
}
