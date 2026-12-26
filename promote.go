package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"
)

func cmdPromote(profile, recordID string) int {
	if !validSlug(recordID) {
		errln("ERROR: record-id must be a lowercase ascii hyphen slug")
		return 1
	}
	code := 1
	err := withCaptureLock(profile, func() error {
		code = promoteLocked(profile, recordID)
		return nil
	})
	if err != nil {
		errln("ERROR: unsafe promote directory")
		return 1
	}
	return code
}

func promoteLocked(profile, recordID string) int {
	relSrc := "intake/01-capture/" + recordID + ".md"
	src, err := checkedParts(profile, []string{"intake", "01-capture", recordID + ".md"}, false)
	if err != nil {
		errln("ERROR: unsafe promote directory")
		return 1
	}
	if isLink(src) || !isFilePath(src) {
		errln("ERROR: record not found: " + recordID)
		return 1
	}
	raw, err := os.ReadFile(src)
	if err != nil {
		errln("ERROR: cannot read record: " + recordID)
		return 1
	}
	if len(raw) > maxRecordBytes {
		errln("ERROR: record exceeds size bound: " + recordID)
		return 1
	}
	if !utf8Valid(raw) {
		errln("ERROR: record is not valid UTF-8: " + recordID)
		return 1
	}
	text := sourceText(raw)
	if hasSecret(text) {
		errln("ERROR: obvious secret detected; promotion refused")
		return 1
	}
	meta, body, errs := parseMarkdown(text)
	if meta != nil {
		errs = append(errs, validateMeta(meta, body, relSrc, true, []string{"intake", "01-capture"})...)
	} else {
		errs = append(errs, validateMeta(map[string]string{}, body, relSrc, true, []string{"intake", "01-capture"})...)
	}
	if meta != nil {
		for _, field := range recordFields {
			if _, ok := meta[field]; ok {
				continue
			}
			present := false
			for _, e := range errs {
				if strings.Contains(e, field) {
					present = true
					break
				}
			}
			if !present {
				errs = append(errs, "missing frontmatter field: "+field)
			}
		}
	}
	if len(errs) > 0 {
		for _, m := range dedupeSorted(errs) {
			errln("ERROR: " + m)
		}
		return 1
	}
	if meta["status"] != "candidate" {
		errln("ERROR: record is not a candidate: " + recordID)
		return 1
	}
	records, _ := analyze(profile)
	byID := map[string][]*krecord{}
	var candidate *krecord
	for _, rec := range records {
		rid := rec.meta["id"]
		if validSlug(rid) {
			byID[rid] = append(byID[rid], rec)
		}
		if len(rec.folder) == 2 && rec.folder[0] == "intake" && rec.folder[1] == "01-capture" && rid == recordID && candidate == nil {
			candidate = rec
		}
	}
	if candidate == nil {
		errln("ERROR: record not found: " + recordID)
		return 1
	}
	if len(candidate.errs) > 0 {
		for _, m := range dedupeSorted(candidate.errs) {
			errln("ERROR: " + m)
		}
		return 1
	}
	if len(byID[recordID]) > 1 {
		errln("ERROR: duplicate id: " + recordID)
		return 1
	}
	sup := meta["supersedes"]
	var targetRec *krecord
	var targetRaw []byte
	var archiveParts []string
	if sup != "" && sup != "null" {
		for _, rec := range records {
			if rec == candidate {
				continue
			}
			if rec.meta["status"] == "verified" && rec.meta["supersedes"] == sup {
				errln("ERROR: supersedes target already superseded: " + sup)
				return 1
			}
		}
		group := byID[sup]
		if len(group) > 1 {
			errln("ERROR: duplicate id: " + sup)
			return 1
		}
		if len(group) > 0 {
			targetRec = group[0]
			ttype := targetRec.meta["type"]
			if _, ok := shelves[ttype]; ok {
				archiveParts = []string{"archive", ttype, sup + ".md"}
			} else {
				archiveParts = []string{"archive", sup + ".md"}
			}
			archivePath, err := checkedParts(profile, archiveParts, false)
			if err != nil {
				errln("ERROR: unsafe promote directory")
				return 1
			}
			if lexists(archivePath) {
				errln("ERROR: archive destination already exists: " + sup)
				return 1
			}
			targetPath, err := checkedParts(profile, strings.Split(targetRec.rel, "/"), false)
			if err != nil {
				errln("ERROR: cannot read supersedes target: " + sup)
				return 1
			}
			targetRaw, err = os.ReadFile(targetPath)
			if err != nil {
				errln("ERROR: cannot read supersedes target: " + sup)
				return 1
			}
		} else if archivedSupersedesExists(profile, sup) {
			targetRec = nil
		} else {
			errln("ERROR: supersedes target not found: " + sup)
			return 1
		}
	}
	shelf := shelves[meta["type"]]
	relDest := "knowledge/" + shelf + "/" + recordID + ".md"
	dest, err := checkedParts(profile, []string{"knowledge", shelf, recordID + ".md"}, false)
	if err != nil {
		errln("ERROR: unsafe promote directory")
		return 1
	}
	if lexists(dest) {
		errln("ERROR: destination already exists: " + recordID)
		return 1
	}
	lines := strings.Split(text, "\n")
	end := -1
	for i := 1; i < len(lines); i++ {
		if lines[i] == "---" {
			end = i
			break
		}
	}
	if end < 0 {
		errln("ERROR: unterminated YAML frontmatter")
		return 1
	}
	today := time.Now().Format("2006-01-02")
	replaced := map[string]bool{}
	for i := 1; i < end; i++ {
		if strings.HasPrefix(lines[i], "status:") {
			lines[i] = "status: verified"
			replaced["status"] = true
		} else if strings.HasPrefix(lines[i], "last_verified:") {
			lines[i] = "last_verified: " + today
			replaced["last_verified"] = true
		}
	}
	if !replaced["status"] || !replaced["last_verified"] || len(replaced) != 2 {
		errln("ERROR: cannot promote record without status and last_verified fields")
		return 1
	}
	newText := strings.Join(lines, "\n")
	newMeta, newBody, newErrs := parseMarkdown(newText)
	if newMeta != nil {
		newErrs = append(newErrs, validateMeta(newMeta, newBody, relDest, true, []string{"knowledge", shelf})...)
		checkLinks(profile, relDest, newBody, &newErrs)
	} else {
		newErrs = append(newErrs, validateMeta(map[string]string{}, newBody, relDest, true, []string{"knowledge", shelf})...)
	}
	if len(newErrs) > 0 {
		for _, m := range dedupeSorted(newErrs) {
			errln("ERROR: " + m)
		}
		return 1
	}
	destParent, err := ensureDirParts(profile, []string{"knowledge", shelf})
	if err != nil {
		errln("ERROR: unsafe promote directory")
		return 1
	}
	var archiveParent, archivePath string
	if targetRec != nil {
		archiveParent, err = ensureDirParts(profile, archiveParts[:len(archiveParts)-1])
		if err != nil {
			errln("ERROR: unsafe promote directory")
			return 1
		}
		archivePath = filepath.Join(archiveParent, archiveParts[len(archiveParts)-1])
	}
	if targetRec != nil {
		if err := writeExclusiveFile(archiveParent, archivePath, targetRaw, ".agency-promote-"); err != nil {
			errln("ERROR: cannot archive supersedes target: " + sup)
			return 1
		}
	}
	if err := writeExclusiveFile(destParent, dest, []byte(newText), ".agency-promote-"); err != nil {
		if targetRec != nil {
			os.Remove(archivePath)
		}
		errln("ERROR: cannot create promoted record safely")
		return 1
	}
	cleanupOK := true
	if targetRec != nil {
		targetPath, err := checkedParts(profile, strings.Split(targetRec.rel, "/"), false)
		if err != nil || os.Remove(targetPath) != nil {
			cleanupOK = false
		}
	}
	if os.Remove(src) != nil {
		cleanupOK = false
	}
	if !cleanupOK {
		errln("ERROR: promoted record written but source cleanup failed: " + recordID)
		return 1
	}
	outln("promoted: " + relDest)
	return 0
}

var _ = fmt.Sprintf
