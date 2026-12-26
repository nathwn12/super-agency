package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"unicode/utf8"
)

var usageLine = "usage: agency.py [-h] [--ready READY] [--run RUN] [--capacity CAPACITY]\n                 {prepare,validate,proof,batch,dispatch,library,recall,capture,promote,rules,connections,route,brief,full,fleet,compile,check}\n                 [query]\n"

func toStream(f *os.File, s string) {
	s = strings.ReplaceAll(s, "\r\n", "\n")
	s = strings.ReplaceAll(s, "\n", "\r\n")
	f.WriteString(s)
}
func toStdout(s string) { toStream(os.Stdout, s) }
func toStderr(s string) { toStream(os.Stderr, s) }
func outln(s string)     { toStdout(s + "\n") }
func errln(s string)     { toStderr(s + "\n") }
func cliError(msg string) int {
	toStderr(usageLine + "agency.py: error: " + msg + "\n")
	return 2
}

func profilePath() string {
	home, _ := os.UserHomeDir()
	if v, ok := os.LookupEnv("SUPER_AGENCY_PROFILE"); ok {
		return resolvePath(v)
	}
	return resolvePath(filepath.Join(home, ".config", "super-agency"))
}

func readTextFile(p string) (string, error) {
	raw, err := os.ReadFile(p)
	if err != nil {
		return "", err
	}
	if len(raw) >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF {
		raw = raw[3:]
	}
	if !utf8.Valid(raw) {
		return "", fmt.Errorf("invalid utf-8")
	}
	return sourceText(raw), nil
}

func isFile(p string) bool {
	fi, err := os.Lstat(p)
	return err == nil && fi.Mode().IsRegular()
}

func pythonGap(rawArgs []string) int {
	exe, err := os.Executable()
	if err != nil {
		errln(err.Error())
		return 1
	}
	script := filepath.Join(filepath.Dir(exe), "agency.py")
	if !isFile(script) || isLink(script) {
		errln("super-agency: " + rawArgs[0] + " is Python-backed and needs agency.py beside the binary (documented gap)")
		return 1
	}
	cmd := exec.Command("python", append([]string{"-I", "-B", script}, rawArgs...)...)
	cmd.Stdin = os.Stdin
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	cmd.Env = os.Environ()
	if err := cmd.Run(); err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			return ee.ExitCode()
		}
		errln(err.Error())
		return 1
	}
	return 0
}

func main() { os.Exit(runMain(os.Args[1:])) }

func runMain(args []string) int {
	action := ""
	query := ""
	haveQuery := false
	var ready *int
	run := ""
	capacity := 30
	var pos []string
	intVal := func(opt, v string) (int, bool) {
		n, err := strconv.Atoi(v)
		if err != nil {
			toStderr(usageLine + "agency.py: error: argument " + opt + ": invalid int value: '" + v + "'\n")
			return 0, false
		}
		return n, true
	}
	i := 0
	for i < len(args) {
		a := args[i]
		if a == "-h" || a == "--help" {
			toStdout("usage: agency.py [-h] [--ready READY] [--run RUN] [--capacity CAPACITY]\n                 {prepare,validate,proof,batch,dispatch,library,recall,capture,promote,rules,connections,route,brief,full,fleet,compile,check}\n                 [query]\n\nSuper Agency: local, dependency-free specialist retrieval and team planning.\n\npositional arguments:\n  {prepare,validate,proof,batch,dispatch,library,recall,capture,promote,rules,connections,route,brief,full,fleet,compile,check}\n  query\n\noptions:\n  -h, --help            show this help message and exit\n  --ready READY\n  --run RUN\n  --capacity CAPACITY\n")
			return 0
		}
		if a == "--" {
			pos = append(pos, args[i+1:]...)
			break
		}
		if a == "--ready" || a == "--run" || a == "--capacity" || strings.HasPrefix(a, "--ready=") || strings.HasPrefix(a, "--run=") || strings.HasPrefix(a, "--capacity=") {
			name := a
			val := ""
			if k := strings.IndexByte(a, '='); k >= 0 {
				name, val = a[:k], a[k+1:]
			} else {
				if i+1 >= len(args) {
					toStderr(usageLine + "agency.py: error: argument " + a + ": expected one argument\n")
					return 2
				}
				i++
				val = args[i]
			}
			switch name {
			case "--run":
				run = val
			case "--ready":
				n, ok := intVal(name, val)
				if !ok {
					return 2
				}
				ready = &n
			case "--capacity":
				n, ok := intVal(name, val)
				if !ok {
					return 2
				}
				capacity = n
			}
			i++
			continue
		}
		if strings.HasPrefix(a, "-") && a != "-" {
			toStderr(usageLine + "agency.py: error: unrecognized arguments: " + a + "\n")
			return 2
		}
		pos = append(pos, a)
		i++
	}
	if len(pos) == 0 {
		return cliError("the following arguments are required: action")
	}
	action = pos[0]
	choices := strings.Fields("prepare validate proof batch dispatch library recall capture promote rules connections route brief full fleet compile check")
	valid := false
	for _, c := range choices {
		if c == action {
			valid = true
		}
	}
	if !valid {
		return cliError("argument action: invalid choice: '" + action + "' (choose from " + strings.Join(quotedChoices(choices), ", ") + ")")
	}
	if len(pos) > 1 {
		query = pos[1]
		haveQuery = true
	}
	if len(pos) > 2 {
		toStderr(usageLine + "agency.py: error: unrecognized arguments: " + strings.Join(pos[2:], " ") + "\n")
		return 2
	}
	switch action {
	case "prepare":
		matches := route(query)
		if ambiguous(matches) {
			return cliError("ambiguous specialist, use exact path: " + joinPaths(matches))
		}
		if len(matches) == 0 {
			return cliError("no specialist matched")
		}
		m := matches[0]
		text, err := readSource(m.path, m.digest)
		if err != nil {
			errln(err.Error())
			return 1
		}
		res := Obj{{"path", m.path}, {"digest", m.digest[:12]}, {"specialist", m.name}, {"brief", brief(text, query, 2400)}}
		if ready != nil {
			obj, err := roster(*ready, run, capacity)
			if err != nil {
				errln(err.Error())
				return 1
			}
			res = append(res, obj...)
		}
		outln(compactJSON(res, false))
		return 0
	case "route":
		matches := route(query)
		arr := Arr{}
		for _, m := range matches {
			var score any = m.score
			if m.exact {
				score = 1000
			}
			arr = append(arr, Obj{{"name", m.name}, {"path", m.path}, {"score", score}})
		}
		outln(compactJSON(arr, true))
		return 0
	case "brief", "full":
		matches := route(query)
		if ambiguous(matches) {
			return cliError("ambiguous specialist, use exact path: " + joinPaths(matches))
		}
		if len(matches) == 0 {
			return cliError("no specialist matched")
		}
		m := matches[0]
		text, err := readSource(m.path, m.digest)
		if err != nil {
			errln(err.Error())
			return 1
		}
		body := text
		if action == "brief" {
			body = brief(text, query, 2400)
		}
		toStdout(m.path + " " + m.digest[:12] + "\n")
		outln(body)
		return 0
	case "batch":
		sc := bufio.NewScanner(os.Stdin)
		sc.Buffer(make([]byte, 64*1024), 16*1024*1024)
		for sc.Scan() {
			line := sc.Text()
			var taskAny any
			if err := json.Unmarshal([]byte(line), &taskAny); err != nil {
				errln("json decode error: " + err.Error())
				return 1
			}
			task, ok := taskAny.(string)
			if !ok {
				errln("task must be a JSON string")
				return 1
			}
			matches := route(task)
			paths := Arr{}
			for _, m := range matches {
				paths = append(paths, m.path)
			}
			res := Obj{{"task", task}, {"paths", paths}}
			if ambiguous(matches) {
				res = append(res, KV{"error", "ambiguous specialist, use exact path"})
			} else if len(matches) > 0 {
				m := matches[0]
				text, err := readSource(m.path, m.digest)
				if err != nil {
					errln(err.Error())
					return 1
				}
				res = append(res, KV{"digest", m.digest[:12]}, KV{"brief", brief(text, task, 2400)})
			}
			outln(compactJSON(res, true))
		}
		if err := sc.Err(); err != nil {
			errln(err.Error())
			return 1
		}
		return 0
	case "fleet":
		n, err := strconv.Atoi(strings.TrimSpace(query))
		if err != nil {
			errln("invalid literal for int() with base 10: '" + query + "'")
			return 1
		}
		obj, err := roster(n, run, capacity)
		if err != nil {
			errln(err.Error())
			return 1
		}
		outln(compactJSON(obj, true))
		return 0
	case "compile":
		compiled, err := compileIndexEmbedded()
		if err != nil {
			errln(err.Error())
			return 1
		}
		exe, err := os.Executable()
		if err != nil {
			errln(err.Error())
			return 1
		}
		if err := os.WriteFile(filepath.Join(filepath.Dir(exe), "agency-index.json"), []byte(compiled), 0644); err != nil {
			errln(err.Error())
			return 1
		}
		return 0
	case "check":
		compiled, err := compileIndexEmbedded()
		if err != nil {
			errln(err.Error())
			return 1
		}
		loadCatalog()
		if compiled != embeddedIndexTxt {
			return cliError("stale index")
		}
		outln(fmt.Sprintf("%d specialists verified", len(catEntries)))
		return 0
	}
	rawArgs := append([]string{action}, args...)
	_ = rawArgs
	return runProfileOrGap(action, query, haveQuery, args)
}

func quotedChoices(c []string) []string {
	out := make([]string, len(c))
	for i, s := range c {
		out[i] = "'" + s + "'"
	}
	return out
}

func joinPaths(m []match) string {
	p := make([]string, len(m))
	for i, x := range m {
		p[i] = x.path
	}
	return strings.Join(p, ", ")
}

func runProfileOrGap(action, query string, haveQuery bool, rawArgs []string) int {
	if action == "dispatch" || action == "proof" {
		return pythonGap(append([]string{action}, rawArgs...))
	}
	profile := profilePath()
	if fi, err := os.Stat(profile); err != nil || !fi.IsDir() {
		return cliError(fmt.Sprintf("missing private profile at %s: create it or set SUPER_AGENCY_PROFILE to a profile directory containing HOUSE-RULES.md", profile))
	}
	switch action {
	case "rules":
		rp := filepath.Join(profile, "HOUSE-RULES.md")
		if !isFile(rp) {
			return cliError(fmt.Sprintf("missing HOUSE-RULES.md in profile %s: create HOUSE-RULES.md in the profile directory", profile))
		}
		text, err := readTextFile(rp)
		if err != nil {
			return cliError(fmt.Sprintf("cannot read HOUSE-RULES.md in profile %s", profile))
		}
		outln(text)
		return 0
	case "connections":
		return cmdConnections(profile)
	case "library":
		q := ""
		if haveQuery && query != "" {
			q = query
		}
		outln(catalogOutput(profile, q))
		return 0
	}
	// recall, validate, capture, promote: Python-backed gap; delegate to agency.py beside the binary.
	carry := []string{action}
	if haveQuery {
		carry = append(carry, query)
	}
	for i := 0; i < len(rawArgs); i++ {
		if rawArgs[i] == "--ready" || rawArgs[i] == "--run" || rawArgs[i] == "--capacity" {
			carry = append(carry, rawArgs[i])
			if i+1 < len(rawArgs) {
				carry = append(carry, rawArgs[i+1])
				i++
			}
		}
	}
	return pythonGap(carry)
}

func cmdConnections(profile string) int {
	mp := filepath.Join(profile, "connections.json")
	if !isFile(mp) {
		return cliError(fmt.Sprintf("missing connections.json in profile %s: create connections.json in the profile directory", profile))
	}
	raw, err := os.ReadFile(mp)
	if err != nil {
		return cliError(fmt.Sprintf("invalid connections.json in profile %s: fix or recreate connections.json", profile))
	}
	raw = []byte(strings.TrimPrefix(string(raw), "\ufeff"))
	var manifestAny any
	if err := json.Unmarshal(raw, &manifestAny); err != nil {
		return cliError(fmt.Sprintf("invalid connections.json in profile %s: fix or recreate connections.json", profile))
	}
	var manifest []string
	switch m := manifestAny.(type) {
	case []any:
		for _, x := range m {
			s, ok := x.(string)
			if !ok {
				return cliError(fmt.Sprintf("invalid connections.json in profile %s: fix or recreate connections.json", profile))
			}
			manifest = append(manifest, s)
		}
	case map[string]any:
		for k := range m {
			manifest = append(manifest, k)
		}
	default:
		return cliError(fmt.Sprintf("invalid connections.json in profile %s: fix or recreate connections.json", profile))
	}
	rp := filepath.Join(profile, "HOUSE-RULES.md")
	if !isFile(rp) {
		return cliError(fmt.Sprintf("missing HOUSE-RULES.md in profile %s: create HOUSE-RULES.md in the profile directory", profile))
	}
	policy, err := readTextFile(rp)
	if err != nil {
		return cliError(fmt.Sprintf("cannot read HOUSE-RULES.md in profile %s", profile))
	}
	parts := strings.SplitN(policy, "## Fallback supplied to agents", 2)
	if len(parts) < 2 {
		return cliError("HOUSE-RULES.md has no Fallback supplied to agents section")
	}
	fallback := parts[1]
	if k := strings.Index(fallback, "## Maintenance"); k >= 0 {
		fallback = fallback[:k]
	}
	if k := strings.Index(fallback, "<!-- connect:core-end -->"); k >= 0 {
		fallback = fallback[:k]
	}
	fallback = strings.TrimSpace(fallback)
	if len(manifest) == 0 || fallback == "" {
		return cliError("empty manifest or fallback")
	}
	home, _ := os.UserHomeDir()
	exclude := map[string]bool{".config/muse/agents/manager.md": true, ".config/muse/agents/general-purpose.md": true}
	for _, rel := range manifest {
		if exclude[rel] {
			continue
		}
		unsafe := strings.HasPrefix(rel, "/") || strings.HasPrefix(rel, "\\") || filepath.IsAbs(rel)
		for _, seg := range strings.FieldsFunc(rel, func(r rune) bool { return r == '/' || r == '\\' }) {
			if seg == ".." {
				unsafe = true
			}
		}
		target := filepath.Join(home, filepath.FromSlash(rel))
		abs, err := filepath.Abs(target)
		if err != nil || unsafe || filepath.Clean(abs) != abs || resolvePath(abs) != abs || !isWithin(home, abs) {
			return cliError("unsafe connection")
		}
		fi, err := os.Lstat(target)
		if err != nil || !fi.Mode().IsRegular() {
			return cliError("missing connection " + rel)
		}
		connected, err := readTextFile(target)
		if err != nil {
			return cliError("cannot read connection " + rel)
		}
		if !strings.Contains(connected, fallback) {
			return cliError("stale connection " + rel)
		}
	}
	outln(fmt.Sprintf("%d connections verified", len(manifest)))
	return 0
}
