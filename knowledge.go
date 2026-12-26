package main

import (
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode/utf8"
)

var (
	shelves      = map[string]string{"principle": "principles", "decision": "decisions", "lesson": "lessons", "pattern": "patterns"}
	typeOrder    = []string{"principle", "decision", "lesson", "pattern"}
	recordFields = []string{"id", "type", "scope", "status", "evidence", "last_verified", "supersedes", "description", "source", "provenance"}
	slugRe       = regexp.MustCompile("^[a-z0-9]+(?:-[a-z0-9]+)*$")
	isoRe        = regexp.MustCompile("^\\d{4}-\\d{2}-\\d{2}$")
	fmKeyRe      = regexp.MustCompile("^[a-z][a-z0-9_]*$")
	controlRe    = regexp.MustCompile("[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f]")
	urlSchemes   = map[string]bool{"http": true, "https": true, "mailto": true, "tel": true}
	secretRes    = []*regexp.Regexp{
		regexp.MustCompile("-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
		regexp.MustCompile("\\bAKIA[0-9A-Z]{16}\\b"),
		regexp.MustCompile("\\bASIA[0-9A-Z]{16}\\b"),
		regexp.MustCompile("\\bgh[pousr]_[A-Za-z0-9]{20,}\\b"),
		regexp.MustCompile("\\bgithub_pat_[A-Za-z0-9_]{20,}\\b"),
		regexp.MustCompile("\\bsk-(?:ant-)?[A-Za-z0-9_-]{16,}\\b"),
		regexp.MustCompile("\\bxox[baprs]-[A-Za-z0-9-]{10,}\\b"),
		regexp.MustCompile("\\bAIza[0-9A-Za-z_-]{30,}\\b"),
		regexp.MustCompile("(?i)\\bbearer\\s+[A-Za-z0-9._~+/=-]{16,}"),
		regexp.MustCompile("(?i)\\bauthorization\\b\\s*[:=]\\s*['\"]?(?:bearer|basic)\\s+[A-Za-z0-9._~+/=-]{8,}"),
		regexp.MustCompile("(?i)\\b(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret)\\b\\s*[:=]\\s*['\"]?[A-Za-z0-9_./+=-]{12,}"),
	}
)

const (
	maxSlug        = 80
	maxRecordBytes = 64 * 1024
	maxInputBytes  = 64 * 1024
	maxQueryChars  = 512
)

var errUnsafe = errors.New("unsafe path")

func hasSecret(text string) bool {
	for _, re := range secretRes {
		if re.MatchString(text) {
			return true
		}
	}
	return false
}

func validSlug(v string) bool { return len(v) <= maxSlug && slugRe.MatchString(v) }

func validIsoDate(v string) bool {
	if !isoRe.MatchString(v) {
		return false
	}
	_, err := time.Parse("2006-01-02", v)
	return err == nil
}

func normalizeText(s string) string {
	s = strings.TrimPrefix(s, "\ufeff")
	s = strings.ReplaceAll(s, "\r\n", "\n")
	return strings.ReplaceAll(s, "\r", "\n")
}

func containsStr(list []string, v string) bool {
	for _, x := range list {
		if x == v {
			return true
		}
	}
	return false
}

func parseMarkdown(text string) (map[string]string, string, []string) {
	errs := []string{}
	text = normalizeText(text)
	if controlRe.MatchString(text) {
		errs = append(errs, "control characters not allowed")
	}
	lines := strings.Split(text, "\n")
	if len(lines) == 0 || lines[0] != "---" {
		return nil, "", append(errs, "missing YAML frontmatter at line 1")
	}
	end := -1
	for i := 1; i < len(lines); i++ {
		if lines[i] == "---" {
			end = i
			break
		}
	}
	if end < 0 {
		return nil, "", append(errs, "unterminated YAML frontmatter")
	}
	meta := map[string]string{}
	for _, line := range lines[1:end] {
		if line == "" {
			errs = append(errs, "blank line in frontmatter")
			continue
		}
		if line[0] == ' ' || line[0] == '\t' {
			errs = append(errs, "indented frontmatter line")
			continue
		}
		idx := strings.Index(line, ":")
		if idx < 0 {
			errs = append(errs, "malformed frontmatter line")
			continue
		}
		key := strings.TrimSpace(line[:idx])
		value := strings.TrimSpace(line[idx+1:])
		if !fmKeyRe.MatchString(key) {
			errs = append(errs, "invalid frontmatter key")
			continue
		}
		if _, dup := meta[key]; dup {
			errs = append(errs, "duplicate frontmatter field: "+key)
			continue
		}
		if !containsStr(recordFields, key) {
			errs = append(errs, "unknown frontmatter field: "+key)
			continue
		}
		if value == "" {
			errs = append(errs, "empty frontmatter field: "+key)
			continue
		}
		if strings.ContainsRune("\"'|>[{&*!%@\x60", rune(value[0])) {
			errs = append(errs, "frontmatter value must be plain unquoted one-line: "+key)
			continue
		}
		if controlRe.MatchString(value) || strings.Contains(value, "\t") {
			errs = append(errs, "frontmatter value must be one plain line: "+key)
			continue
		}
		meta[key] = value
	}
	for _, field := range recordFields {
		if _, ok := meta[field]; ok {
			continue
		}
		present := false
		for _, e := range errs {
			if strings.Contains(e, "field: "+field) {
				present = true
				break
			}
		}
		if !present {
			errs = append(errs, "missing frontmatter field: "+field)
		}
	}
	return meta, strings.Join(lines[end+1:], "\n"), errs
}

func validateMeta(meta map[string]string, body, relPath string, hasRel bool, folder []string) []string {
	errs := []string{}
	idv, hasID := meta["id"]
	if hasID && !validSlug(idv) {
		errs = append(errs, "id must be a lowercase ascii hyphen slug")
	}
	if hasRel && idv != "" {
		stem := relPath
		if i := strings.LastIndex(relPath, "/"); i >= 0 {
			stem = relPath[i+1:]
		}
		if i := strings.LastIndex(stem, "."); i >= 0 {
			stem = stem[:i]
		}
		if idv != stem {
			errs = append(errs, "id does not match filename stem")
		}
	}
	typ, hasType := meta["type"]
	if hasType {
		if _, ok := shelves[typ]; !ok {
			errs = append(errs, "invalid type")
		}
	}
	if sc, ok := meta["scope"]; ok && sc != "universal" {
		errs = append(errs, "scope must be universal")
	}
	status, hasStatus := meta["status"]
	if hasStatus && status != "candidate" && status != "verified" {
		errs = append(errs, "invalid status")
	}
	if ev, ok := meta["evidence"]; ok && strings.TrimSpace(ev) == "" {
		errs = append(errs, "evidence must be a nonempty reference")
	}
	if lv, ok := meta["last_verified"]; ok {
		if lv == "pending" {
			if status == "verified" {
				errs = append(errs, "verified record needs an ISO date for last_verified")
			}
		} else if !validIsoDate(lv) {
			errs = append(errs, "last_verified must be an ISO date or pending for candidate")
		} else if status == "candidate" {
			errs = append(errs, "candidate records need last_verified: pending")
		}
	}
	if sup, ok := meta["supersedes"]; ok {
		if sup != "null" && !validSlug(sup) {
			errs = append(errs, "supersedes must be a record id or null")
		} else if sup == idv {
			errs = append(errs, "supersedes cannot reference itself")
		}
	}
	if desc, ok := meta["description"]; ok && (desc == "" || strings.Contains(desc, "\n") || utf8.RuneCountInString(desc) > 1000) {
		errs = append(errs, "description must be one nonempty line")
	}
	if strings.TrimSpace(body) == "" {
		errs = append(errs, "empty markdown body")
	}
	if folder != nil {
		if len(folder) == 2 && folder[0] == "intake" && folder[1] == "01-capture" {
			if status == "verified" {
				errs = append(errs, "verified records are only allowed in knowledge")
			}
		} else if len(folder) == 2 && folder[0] == "knowledge" {
			shelf := folder[1]
			if status == "candidate" {
				errs = append(errs, "candidates are only allowed in intake/01-capture")
			}
			known := false
			for _, s := range typeOrder {
				if shelves[s] == shelf {
					known = true
				}
			}
			if !known {
				errs = append(errs, "unknown knowledge shelf")
			} else if want, ok := shelves[typ]; ok && want != shelf {
				errs = append(errs, "type does not match knowledge shelf")
			}
		}
	}
	return errs
}

func checkedParts(root string, parts []string, mustExist bool) (string, error) {
	if !isDirPath(root) || isLink(root) {
		return "", errUnsafe
	}
	cur := root
	for _, part := range parts {
		if part == "" || part == "." || part == ".." || strings.ContainsAny(part, "/\\:") {
			return "", errUnsafe
		}
		cur = filepath.Join(cur, part)
		if lexists(cur) && isLink(cur) {
			return "", errUnsafe
		}
	}
	if !isWithin(root, cur) {
		return "", errUnsafe
	}
	if mustExist && !lexists(cur) {
		return "", errUnsafe
	}
	return cur, nil
}

func ensureDirParts(root string, parts []string) (string, error) {
	if !isDirPath(root) || isLink(root) {
		return "", errUnsafe
	}
	cur := root
	for _, part := range parts {
		if part == "" || part == "." || part == ".." || strings.ContainsAny(part, "/\\:") {
			return "", errUnsafe
		}
		cur = filepath.Join(cur, part)
		if lexists(cur) {
			if isLink(cur) || !isDirPath(cur) {
				return "", errUnsafe
			}
		} else {
			if err := os.Mkdir(cur, 0o777); err != nil && !os.IsExist(err) {
				return "", errUnsafe
			}
			if isLink(cur) || !isDirPath(cur) {
				return "", errUnsafe
			}
		}
		if !isWithin(root, cur) {
			return "", errUnsafe
		}
	}
	return cur, nil
}

func isDirPath(p string) bool {
	fi, err := os.Lstat(p)
	return err == nil && fi.IsDir()
}

func isFilePath(p string) bool {
	fi, err := os.Lstat(p)
	return err == nil && fi.Mode().IsRegular()
}

func exactPartsExist(root string, parts []string) bool {
	cur := root
	for _, part := range parts {
		entries, err := os.ReadDir(cur)
		if err != nil {
			return false
		}
		found := false
		for _, e := range entries {
			if e.Name() == part {
				found = true
				break
			}
		}
		if !found {
			return false
		}
		cur = filepath.Join(cur, part)
	}
	return true
}

func archivedSupersedesExists(root, slug string) bool {
	if !validSlug(slug) {
		return false
	}
	cands := [][]string{{"archive", slug + ".md"}}
	for _, t := range typeOrder {
		cands = append(cands, []string{"archive", t, slug + ".md"})
	}
	for _, parts := range cands {
		path, err := checkedParts(root, parts, false)
		if err != nil {
			continue
		}
		if !exactPartsExist(root, parts) {
			continue
		}
		if !lexists(path) || isLink(path) {
			continue
		}
		if isFilePath(path) && isWithin(root, path) {
			return true
		}
	}
	return false
}

var (
	fenceRe      = regexp.MustCompile("^\\s*([\\x60]{3,}|~{3,})")
	inlineCodeRe = regexp.MustCompile("[\\x60][^\\x60]*[\\x60]")
	mdLinkRe     = regexp.MustCompile("!?\\[[^\\]]*\\]\\(([^)]+)\\)")
	refLinkRe    = regexp.MustCompile("(?m)^\\s*\\[[^\\]]+\\]:\\s*(\\S+)")
	titleLinkRe  = regexp.MustCompile("^(\\S+)\\s+[\"'(].*$")
	schemeRe     = regexp.MustCompile("^([A-Za-z][A-Za-z0-9+.-]*):")
)

func stripCode(text string) string {
	kept := []string{}
	fence := byte(0)
	for _, line := range strings.Split(text, "\n") {
		if m := fenceRe.FindStringSubmatch(line); m != nil {
			marker := m[1][0]
			if fence == 0 {
				fence = marker
			} else if fence == marker {
				fence = 0
			}
			continue
		}
		if fence != 0 {
			continue
		}
		kept = append(kept, inlineCodeRe.ReplaceAllString(line, ""))
	}
	return strings.Join(kept, "\n")
}

func parseLinkTarget(raw string) string {
	raw = strings.TrimSpace(raw)
	if strings.HasPrefix(raw, "<") {
		if end := strings.Index(raw, ">"); end != -1 {
			return strings.TrimSpace(raw[1:end])
		}
	}
	if m := titleLinkRe.FindStringSubmatch(raw); m != nil {
		return m[1]
	}
	return raw
}

func iterLinks(body string) []string {
	cleaned := stripCode(body)
	out := []string{}
	for _, m := range mdLinkRe.FindAllStringSubmatch(cleaned, -1) {
		out = append(out, parseLinkTarget(m[1]))
	}
	for _, m := range refLinkRe.FindAllStringSubmatch(cleaned, -1) {
		out = append(out, parseLinkTarget(m[1]))
	}
	return out
}

func checkLinks(root, relPath, body string, warnings *[]string) {
	baseParts := strings.Split(relPath, "/")
	if len(baseParts) > 0 {
		baseParts = baseParts[:len(baseParts)-1]
	}
	for _, target := range iterLinks(body) {
		if target == "" || strings.HasPrefix(target, "#") {
			continue
		}
		if m := schemeRe.FindStringSubmatch(target); m != nil {
			if urlSchemes[strings.ToLower(m[1])] {
				continue
			}
			*warnings = append(*warnings, "disallowed link scheme")
			continue
		}
		if strings.HasPrefix(target, "/") || strings.HasPrefix(target, "\\") {
			*warnings = append(*warnings, "absolute link path not allowed")
			continue
		}
		if strings.Contains(target, "\\") {
			*warnings = append(*warnings, "link must use forward slashes")
			continue
		}
		pathPart := target
		if i := strings.Index(pathPart, "#"); i >= 0 {
			pathPart = pathPart[:i]
		}
		if i := strings.Index(pathPart, "?"); i >= 0 {
			pathPart = pathPart[:i]
		}
		if pathPart == "" {
			continue
		}
		if strings.Contains(pathPart, ":") {
			*warnings = append(*warnings, "link path must be relative")
			continue
		}
		parts := append([]string{}, baseParts...)
		escaped, badPart := false, false
		for _, piece := range strings.Split(pathPart, "/") {
			if piece == "" || piece == "." {
				continue
			}
			if piece == ".." {
				if len(parts) == 0 {
					escaped = true
					break
				}
				parts = parts[:len(parts)-1]
			} else {
				if strings.Contains(piece, "\\") || strings.Contains(piece, ":") {
					badPart = true
					break
				}
				parts = append(parts, piece)
			}
		}
		if escaped {
			*warnings = append(*warnings, "link escapes project root")
			continue
		}
		if badPart {
			*warnings = append(*warnings, "invalid link path")
			continue
		}
		resolved, err := checkedParts(root, parts, false)
		if err != nil {
			*warnings = append(*warnings, "link uses unsafe path or link")
			continue
		}
		if !isWithin(root, resolved) {
			*warnings = append(*warnings, "link escapes project root")
			continue
		}
		if !lexists(resolved) {
			*warnings = append(*warnings, "broken link")
			continue
		}
		if !exactPartsExist(root, parts) {
			*warnings = append(*warnings, "broken link: path case mismatch")
			continue
		}
		if isLink(resolved) {
			*warnings = append(*warnings, "link target is a link or junction")
			continue
		}
		if !isFilePath(resolved) && !isDirPath(resolved) {
			*warnings = append(*warnings, "broken link")
		}
	}
}

type krecord struct {
	rel    string
	folder []string
	meta   map[string]string
	body   string
	errs   []string
}

type kerr struct{ rel, msg string }

func analyze(root string) ([]*krecord, []kerr) {
	records := []*krecord{}
	allErrs := []kerr{}
	folders := [][]string{}
	for _, t := range typeOrder {
		folders = append(folders, []string{"knowledge", shelves[t]})
	}
	folders = append(folders, []string{"intake", "01-capture"})
	for _, folder := range folders {
		relDir := strings.Join(folder, "/")
		cur := root
		bad := false
		for index, part := range folder {
			cur = filepath.Join(cur, part)
			if lexists(cur) {
				if isLink(cur) {
					allErrs = append(allErrs, kerr{relDir, "link or junction not allowed in record tree"})
					bad = true
					break
				}
				if index < len(folder)-1 && !isDirPath(cur) {
					allErrs = append(allErrs, kerr{relDir, "expected directory"})
					bad = true
					break
				}
			}
		}
		if bad {
			continue
		}
		if !lexists(cur) {
			continue
		}
		if !isDirPath(cur) {
			allErrs = append(allErrs, kerr{relDir, "expected directory"})
			continue
		}
		entries, err := os.ReadDir(cur)
		if err != nil {
			allErrs = append(allErrs, kerr{relDir, "cannot list directory"})
			continue
		}
		sort.SliceStable(entries, func(i, j int) bool { return entries[i].Name() < entries[j].Name() })
		for _, entry := range entries {
			erel := relDir + "/" + entry.Name()
			p := filepath.Join(cur, entry.Name())
			if isLink(p) {
				allErrs = append(allErrs, kerr{erel, "link or junction not allowed"})
				continue
			}
			fi, statErr := os.Lstat(p)
			if statErr == nil && fi.IsDir() {
				allErrs = append(allErrs, kerr{erel, "nested folder not allowed in record tree"})
				continue
			}
			if entry.Name() == "CONTEXT.md" {
				continue
			}
			if statErr != nil || !fi.Mode().IsRegular() || filepath.Ext(entry.Name()) != ".md" {
				continue
			}
			raw, readErr := os.ReadFile(p)
			if readErr != nil {
				allErrs = append(allErrs, kerr{erel, "cannot read record"})
				continue
			}
			if len(raw) > maxRecordBytes {
				allErrs = append(allErrs, kerr{erel, "record exceeds size bound"})
				continue
			}
			if !utf8.Valid(raw) {
				if hasSecret(strings.ToValidUTF8(string(raw), "\uFFFD")) {
					allErrs = append(allErrs, kerr{erel, "obvious secret detected"})
				} else {
					allErrs = append(allErrs, kerr{erel, "record is not valid UTF-8"})
				}
				continue
			}
			text := sourceText(raw)
			if hasSecret(text) {
				allErrs = append(allErrs, kerr{erel, "obvious secret detected"})
				continue
			}
			meta, body, localErrs := parseMarkdown(text)
			if meta != nil {
				localErrs = append(localErrs, validateMeta(meta, body, erel, true, folder)...)
				checkLinks(root, erel, body, &localErrs)
			} else {
				localErrs = append(localErrs, validateMeta(map[string]string{}, body, erel, true, folder)...)
			}
			for _, m := range localErrs {
				allErrs = append(allErrs, kerr{erel, m})
			}
			records = append(records, &krecord{rel: erel, folder: folder, meta: meta, body: body, errs: localErrs})
		}
	}
	byID := map[string][]*krecord{}
	descKey := func(typ, desc string) string {
		return typ + "\x00" + strings.Join(strings.Fields(strings.ToLower(desc)), " ")
	}
	byDesc := map[string][]*krecord{}
	for _, rec := range records {
		if id, ok := rec.meta["id"]; ok && validSlug(id) {
			byID[id] = append(byID[id], rec)
		}
		typ := rec.meta["type"]
		desc := rec.meta["description"]
		if _, isType := shelves[typ]; isType && desc != "" {
			k := descKey(typ, desc)
			byDesc[k] = append(byDesc[k], rec)
		}
	}
	ids := make([]string, 0, len(byID))
	for k := range byID {
		ids = append(ids, k)
	}
	sort.Strings(ids)
	for _, id := range ids {
		group := byID[id]
		if len(group) > 1 {
			for _, rec := range group[1:] {
				msg := "duplicate id: " + id
				allErrs = append(allErrs, kerr{rec.rel, msg})
				rec.errs = append(rec.errs, msg)
			}
		}
	}
	descKeys := make([]string, 0, len(byDesc))
	for k := range byDesc {
		descKeys = append(descKeys, k)
	}
	sort.Strings(descKeys)
	for _, k := range descKeys {
		group := byDesc[k]
		if len(group) > 1 {
			typ := k[:strings.Index(k, "\x00")]
			for _, rec := range group[1:] {
				msg := "duplicate description in " + typ
				allErrs = append(allErrs, kerr{rec.rel, msg})
				rec.errs = append(rec.errs, msg)
			}
		}
	}
	for _, rec := range records {
		sup := rec.meta["supersedes"]
		if sup != "" && sup != "null" && validSlug(sup) {
			idv := rec.meta["id"]
			_, active := byID[sup]
			if sup != idv && !active && !archivedSupersedesExists(root, sup) {
				msg := "supersedes target not found: " + sup
				allErrs = append(allErrs, kerr{rec.rel, msg})
				rec.errs = append(rec.errs, msg)
			} else if sup != idv && active && rec.meta["status"] == "verified" {
				msg := "supersedes target still active: " + sup
				allErrs = append(allErrs, kerr{rec.rel, msg})
				rec.errs = append(rec.errs, msg)
			}
		}
	}
	return records, allErrs
}

func sortedUniqueErrs(errs []kerr) []kerr {
	sort.SliceStable(errs, func(i, j int) bool {
		if errs[i].rel != errs[j].rel {
			return errs[i].rel < errs[j].rel
		}
		return errs[i].msg < errs[j].msg
	})
	out := []kerr{}
	for _, e := range errs {
		if len(out) == 0 || out[len(out)-1] != e {
			out = append(out, e)
		}
	}
	return out
}
