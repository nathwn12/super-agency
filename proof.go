package main

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

func utf8Valid(b []byte) bool {
	return utf8ValidImpl(b)
}

func proofSnapshot(root string, contract map[string]any) (string, error) {
	if len(contract) == 0 {
		return "", errors.New("empty contract")
	}
	files := map[string]string{}
	keys := make([]string, 0, len(contract))
	for k := range contract {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, key := range keys {
		itemAny := contract[key]
		item, ok := itemAny.(map[string]any)
		if !ok {
			return "", errors.New("missing requirement, check or files")
		}
		check, _ := item["check"].(string)
		filesAny, _ := item["files"].([]any)
		if strings.TrimSpace(key) == "" || strings.TrimSpace(check) == "" || len(filesAny) == 0 {
			return "", errors.New("missing requirement, check or files")
		}
		for _, fAny := range filesAny {
			name, ok := fAny.(string)
			if !ok {
				return "", errors.New("expected a regular project file")
			}
			if !safeProjectPath(root, name) {
				return "", errors.New("expected a regular project file")
			}
			raw, err := os.ReadFile(filepath.Join(root, filepath.FromSlash(name)))
			if err != nil {
				return "", errors.New("expected a regular project file")
			}
			sum := sha256.Sum256(raw)
			files[name] = hex.EncodeToString(sum[:])
		}
	}
	payload := canonicalContractFiles(contract, files)
	sum := sha256.Sum256([]byte(payload))
	return hex.EncodeToString(sum[:]), nil
}

func safeProjectPath(root, name string) bool {
	if name == "" || filepath.IsAbs(name) || strings.HasPrefix(name, "/") || strings.HasPrefix(name, "\\") {
		return false
	}
	if len(name) > 1 && name[1] == ':' {
		return false
	}
	for _, part := range strings.FieldsFunc(name, func(r rune) bool { return r == '/' || r == '\\' }) {
		if part == ".." {
			return false
		}
	}
	p := filepath.Join(root, filepath.FromSlash(name))
	if resolvePath(p) != filepath.Join(resolvePath(root), filepath.FromSlash(name)) {
		return false
	}
	return isFilePath(p)
}

func canonicalContractFiles(contract map[string]any, files map[string]string) string {
	var b strings.Builder
	b.WriteString("[")
	keys := make([]string, 0, len(contract))
	for k := range contract {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for i, key := range keys {
		if i > 0 {
			b.WriteString(", ")
		}
		item := contract[key].(map[string]any)
		check, _ := item["check"].(string)
		names := []string{}
		if filesAny, ok := item["files"].([]any); ok {
			for _, f := range filesAny {
				if s, ok := f.(string); ok {
					names = append(names, s)
				}
			}
		}
		b.WriteString("{" + jsonQuote(key, false) + ": {" + jsonQuote("check", false) + ": " + jsonQuote(check, false) + ", " + jsonQuote("files", false) + ": [")
		for j, n := range names {
			if j > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(n, false))
		}
		b.WriteString("]}}")
	}
	b.WriteString(", {")
	fkeys := make([]string, 0, len(files))
	for k := range files {
		fkeys = append(fkeys, k)
	}
	sort.Strings(fkeys)
	for i, k := range fkeys {
		if i > 0 {
			b.WriteString(", ")
		}
		b.WriteString(jsonQuote(k, false) + ": " + jsonQuote(files[k], false))
	}
	b.WriteString("}]")
	return b.String()
}

func cmdProof(profile string) int {
	raw, err := readStdinLimited(64 * 1024 * 1024)
	if err != nil {
		errln(err.Error())
		return 1
	}
	var data map[string]any
	dec := json.NewDecoder(strings.NewReader(string(raw)))
	dec.UseNumber()
	if err := dec.Decode(&data); err != nil {
		errln(jsonDecodeLine(raw))
		return 1
	}
	cwd, err := os.Getwd()
	if err != nil {
		errln(err.Error())
		return 1
	}
	if receiptsAny, ok := data["receipts"]; ok {
		contract, _ := data["contract"].(map[string]any)
		digest, _ := data["digest"].(string)
		receipts, _ := receiptsAny.(map[string]any)
		msg, err := proofVerify(cwd, contract, digest, receipts)
		if err != nil {
			errln(err.Error())
			return 1
		}
		outln(msg)
		return 0
	}
	contract, _ := data["contract"].(map[string]any)
	digest, err := proofSnapshot(cwd, contract)
	if err != nil {
		errln(err.Error())
		return 1
	}
	outln(digest)
	return 0
}

func proofVerify(root string, contract map[string]any, digest string, receipts map[string]any) (string, error) {
	snap, err := proofSnapshot(root, contract)
	if err != nil {
		return "", err
	}
	if snap != digest {
		return "", errors.New("changed inputs or missing evidence")
	}
	if len(receipts) != len(contract) {
		return "", errors.New("changed inputs or missing evidence")
	}
	for k := range contract {
		if _, ok := receipts[k]; !ok {
			return "", errors.New("changed inputs or missing evidence")
		}
	}
	keys := make([]string, 0, len(contract))
	for k := range contract {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, key := range keys {
		item, ok := receipts[key].(map[string]any)
		if !ok {
			return "", errors.New("failed or stale check: " + key)
		}
		passed, _ := item["passed"].(bool)
		rdigest, _ := item["digest"].(string)
		evidence, _ := item["evidence"].(string)
		if !passed || rdigest != digest || strings.TrimSpace(evidence) == "" {
			return "", errors.New("failed or stale check: " + key)
		}
	}
	return "Receipts consistent. Independently replay checks before acceptance.", nil
}
