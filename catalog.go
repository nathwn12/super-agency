package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
)

type catalogRow struct {
	key, desc, mode, rel string
}

var descRe = regexp.MustCompile("(?m)^description:[ \\t]*([^\\n]+)")

func lexists(p string) bool {
	_, err := os.Lstat(p)
	return err == nil
}

func isLink(p string) bool {
	fi, err := os.Lstat(p)
	if err != nil {
		return false
	}
	if fi.Mode()&os.ModeSymlink != 0 {
		return true
	}
	return isReparse(fi)
}

func resolvePath(p string) string {
	abs, err := filepath.Abs(p)
	if err != nil {
		return p
	}
	cur := abs
	var tail []string
	for {
		if r, err := filepath.EvalSymlinks(cur); err == nil {
			for i := len(tail) - 1; i >= 0; i-- {
				r = filepath.Join(r, tail[i])
			}
			return r
		}
		parent := filepath.Dir(cur)
		if parent == cur {
			return abs
		}
		tail = append(tail, filepath.Base(cur))
		cur = parent
	}
}

func isWithin(root, p string) bool {
	rr := strings.ToLower(resolvePath(root))
	pr := strings.ToLower(resolvePath(p))
	rel, err := filepath.Rel(rr, pr)
	if err != nil {
		return false
	}
	return rel != ".." && !strings.HasPrefix(rel, ".."+string(os.PathSeparator)) && !filepath.IsAbs(rel)
}

func children(folder string) []string {
	fi, err := os.Lstat(folder)
	if err != nil || isLink(folder) || !fi.IsDir() {
		return nil
	}
	entries, err := os.ReadDir(folder)
	if err != nil {
		return nil
	}
	sort.SliceStable(entries, func(i, j int) bool {
		a, b := strings.ToLower(entries[i].Name()), strings.ToLower(entries[j].Name())
		if a != b {
			return a < b
		}
		return entries[i].Name() < entries[j].Name()
	})
	out := []string{}
	for _, e := range entries {
		p := filepath.Join(folder, e.Name())
		if isLink(p) {
			continue
		}
		out = append(out, p)
	}
	return out
}

func readHead(p string) string {
	raw, err := os.ReadFile(p)
	if err != nil {
		return ""
	}
	raw = bytes.TrimPrefix(raw, []byte{0xEF, 0xBB, 0xBF})
	s := strings.ToValidUTF8(string(raw), "\uFFFD")
	s = strings.ReplaceAll(s, "\r\n", "\n")
	s = strings.ReplaceAll(s, "\r", "\n")
	return truncRunes(s, 4096)
}

func modeAuto(head string) bool {
	if !strings.HasPrefix(head, "---\n") {
		return false
	}
	pos := 4
	for pos <= len(head) {
		idx := strings.IndexByte(head[pos:], '\n')
		if idx < 0 {
			return false
		}
		line := head[pos : pos+idx]
		if line == "---" {
			return false
		}
		if line == "mode: auto" {
			return true
		}
		pos += idx + 1
	}
	return false
}

func catalogRows(root, query string) []catalogRow {
	rows := []catalogRow{}
	add := func(key, p string, local bool) {
		fi, err := os.Lstat(p)
		if err != nil || isLink(p) || !fi.Mode().IsRegular() {
			return
		}
		abs, err := filepath.Abs(p)
		if err != nil || resolvePath(abs) != abs {
			return
		}
		if query != "" {
			lf := strings.ToLower(key)
			short := lf
			if i := strings.LastIndex(lf, "/"); i >= 0 {
				short = lf[i+1:]
			}
			if query != lf && query != short {
				return
			}
		}
		head := readHead(p)
		desc := ""
		if loc := descRe.FindStringSubmatchIndex(head); loc != nil {
			desc = truncRunes(strings.Trim(head[loc[2]:loc[3]], " '\""), 200)
			switch desc {
			case ">-", ">", "|-", "|", ">+", "|+":
				var parts []string
				for _, line := range pySplitLines(head[loc[1]:]) {
					if strings.TrimSpace(line) == "" {
						continue
					}
					if line[0] != ' ' && line[0] != '\t' {
						break
					}
					parts = append(parts, strings.TrimSpace(line))
				}
				desc = truncRunes(strings.Join(parts, " "), 200)
			}
		}
		mode := "manual"
		if local && modeAuto(head) {
			mode = "auto"
		}
		rel, err := filepath.Rel(root, p)
		if err != nil {
			return
		}
		rows = append(rows, catalogRow{key, desc, mode, filepath.ToSlash(rel)})
	}
	for _, author := range children(filepath.Join(root, "skills")) {
		for _, skill := range children(author) {
			add(filepath.Base(author)+"/"+filepath.Base(skill), filepath.Join(skill, "SKILL.md"), false)
		}
	}
	for _, file := range children(filepath.Join(root, "playbooks", "local")) {
		name := filepath.Base(file)
		if filepath.Ext(name) == ".md" {
			add("local/"+strings.TrimSuffix(name, ".md"), file, true)
		}
	}
	return rows
}

func catalogOutput(root, query string) string {
	q := casefold(strings.TrimLeft(strings.TrimSpace(query), "/"))
	arr := Arr{}
	for _, r := range catalogRows(root, q) {
		arr = append(arr, Arr{r.key, r.desc, r.mode, r.rel})
	}
	return compactJSON(arr, true)
}

func compileIndexEmbedded() (string, error) {
	rawDiv, err := embedded.ReadFile("divisions.json")
	if err != nil {
		return "", err
	}
	dec := json.NewDecoder(bytes.NewReader(rawDiv))
	dec.Token()
	var divisions []string
	for dec.More() {
		tok, err := dec.Token()
		if err != nil {
			return "", err
		}
		if tok == "divisions" {
			tok, _ = dec.Token()
			if tok != json.Delim('{') {
				return "", fmt.Errorf("bad divisions")
			}
			for dec.More() {
				k, err := dec.Token()
				if err != nil {
					return "", err
				}
				divisions = append(divisions, k.(string))
				var skip json.RawMessage
				if err := dec.Decode(&skip); err != nil {
					return "", err
				}
			}
			break
		}
	}
	rows := Arr{}
	for _, d := range divisions {
		for _, p := range embeddedFiles(d) {
			raw, err := embedded.ReadFile(p)
			if err != nil {
				return "", err
			}
			body := sourceText(raw)
			parts := strings.SplitN(body, "---", 3)
			if len(parts) < 3 {
				return "", fmt.Errorf("%s", p)
			}
			header := parts[1]
			name, ok := frontField(header, "name")
			if !ok {
				return "", fmt.Errorf("%s", p)
			}
			desc, ok := frontField(header, "description")
			if !ok {
				return "", fmt.Errorf("%s", p)
			}
			h := sha256.Sum256([]byte(body))
			rows = append(rows, Arr{p, name, desc, hex.EncodeToString(h[:])})
		}
	}
	return jsonIndent1(rows) + "\n", nil
}
