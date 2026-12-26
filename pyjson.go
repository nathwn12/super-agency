package main

import (
	"fmt"
	"strings"
)

// pyJSONErrorText reproduces json.decoder's first error message for raw input,
// so malformed JSON reads exactly like the Python implementation. Empty string
// means the document is valid.
func pyJSONErrorText(raw []byte) string {
	p := &pyScan{s: raw}
	p.ws()
	if msg, pos, ok := p.value(); !ok {
		return pyFormatError(msg, p.s, pos)
	}
	p.ws()
	if p.i != len(p.s) {
		return pyFormatError("Extra data", p.s, p.i)
	}
	return ""
}

func jsonDecodeLine(raw []byte) string {
	if msg := pyJSONErrorText(raw); msg != "" {
		return "json.decoder.JSONDecodeError: " + msg
	}
	return "json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)"
}

func pyFormatError(msg string, s []byte, pos int) string {
	if pos > len(s) {
		pos = len(s)
	}
	head := string(s[:pos])
	line := 1 + strings.Count(head, "\n")
	col := pos - strings.LastIndex(head, "\n")
	return fmt.Sprintf("%s: line %d column %d (char %d)", msg, line, col, pos)
}

type pyScan struct {
	s []byte
	i int
}

func (p *pyScan) ws() {
	for p.i < len(p.s) {
		switch p.s[p.i] {
		case ' ', '\t', '\n', '\r':
			p.i++
		default:
			return
		}
	}
}

func pyDigit(c byte) bool { return c >= '0' && c <= '9' }

func pyHex(c byte) bool {
	return pyDigit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F')
}

func (p *pyScan) value() (string, int, bool) {
	if p.i >= len(p.s) {
		return "Expecting value", p.i, false
	}
	switch c := p.s[p.i]; {
	case c == '"':
		return p.str()
	case c == '{':
		return p.object()
	case c == '[':
		return p.array()
	case c == 'n' || c == 't' || c == 'f' || c == 'N' || c == 'I':
		lit := map[byte]string{'n': "null", 't': "true", 'f': "false", 'N': "NaN", 'I': "Infinity"}[c]
		if strings.HasPrefix(string(p.s[p.i:]), lit) {
			p.i += len(lit)
			return "", 0, true
		}
		return "Expecting value", p.i, false
	case c == '-' || pyDigit(c):
		return p.number()
	}
	return "Expecting value", p.i, false
}

func (p *pyScan) number() (string, int, bool) {
	start := p.i
	if p.s[p.i] == '-' {
		p.i++
	}
	if p.i >= len(p.s) {
		return "Expecting value", p.i, false
	}
	if p.s[p.i] == '0' {
		p.i++
	} else if p.s[p.i] >= '1' && p.s[p.i] <= '9' {
		for p.i < len(p.s) && pyDigit(p.s[p.i]) {
			p.i++
		}
	} else {
		return "Expecting value", start, false
	}
	if p.i < len(p.s) && p.s[p.i] == '.' {
		if p.i+1 >= len(p.s) || !pyDigit(p.s[p.i+1]) {
			return "Expecting value", p.i, false
		}
		p.i++
		for p.i < len(p.s) && pyDigit(p.s[p.i]) {
			p.i++
		}
	}
	if p.i < len(p.s) && (p.s[p.i] == 'e' || p.s[p.i] == 'E') {
		p.i++
		if p.i < len(p.s) && (p.s[p.i] == '+' || p.s[p.i] == '-') {
			p.i++
		}
		if p.i >= len(p.s) || !pyDigit(p.s[p.i]) {
			return "Expecting value", p.i, false
		}
		for p.i < len(p.s) && pyDigit(p.s[p.i]) {
			p.i++
		}
	}
	return "", 0, true
}

func (p *pyScan) str() (string, int, bool) {
	start := p.i
	p.i++
	for p.i < len(p.s) {
		c := p.s[p.i]
		if c == '"' {
			p.i++
			return "", 0, true
		}
		if c == '\\' {
			p.i++
			if p.i >= len(p.s) {
				break
			}
			switch p.s[p.i] {
			case '"', '\\', '/', 'b', 'f', 'n', 'r', 't':
				p.i++
			case 'u':
				p.i++
				for k := 0; k < 4; k++ {
					if p.i >= len(p.s) || !pyHex(p.s[p.i]) {
						return "Invalid \\uXXXX escape", p.i, false
					}
					p.i++
				}
			default:
				return "Invalid \\escape", p.i, false
			}
			continue
		}
		if c < 0x20 {
			return "Invalid control character " + pyRepr(c) + " at", p.i, false
		}
		p.i++
	}
	return "Unterminated string starting at", start, false
}

func pyRepr(c byte) string {
	switch c {
	case '\n':
		return "'\\n'"
	case '\r':
		return "'\\r'"
	case '\t':
		return "'\\t'"
	case '\b':
		return "'\\x08'"
	case '\f':
		return "'\\x0c'"
	}
	return fmt.Sprintf("'\\x%02x'", c)
}

func (p *pyScan) object() (string, int, bool) {
	p.i++
	p.ws()
	if p.i < len(p.s) && p.s[p.i] == '}' {
		p.i++
		return "", 0, true
	}
	for {
		if p.i >= len(p.s) || p.s[p.i] != '"' {
			return "Expecting property name enclosed in double quotes", p.i, false
		}
		if msg, pos, ok := p.str(); !ok {
			return msg, pos, false
		}
		p.ws()
		if p.i >= len(p.s) || p.s[p.i] != ':' {
			return "Expecting ':' delimiter", p.i, false
		}
		p.i++
		p.ws()
		if msg, pos, ok := p.value(); !ok {
			return msg, pos, false
		}
		p.ws()
		if p.i < len(p.s) && p.s[p.i] == '}' {
			p.i++
			return "", 0, true
		}
		if p.i >= len(p.s) || p.s[p.i] != ',' {
			return "Expecting ',' delimiter", p.i, false
		}
		comma := p.i
		p.i++
		p.ws()
		if p.i < len(p.s) && p.s[p.i] == '}' {
			return "Illegal trailing comma before end of object", comma, false
		}
	}
}

func (p *pyScan) array() (string, int, bool) {
	p.i++
	p.ws()
	if p.i < len(p.s) && p.s[p.i] == ']' {
		p.i++
		return "", 0, true
	}
	for {
		if msg, pos, ok := p.value(); !ok {
			return msg, pos, false
		}
		p.ws()
		if p.i < len(p.s) && p.s[p.i] == ']' {
			p.i++
			return "", 0, true
		}
		if p.i >= len(p.s) || p.s[p.i] != ',' {
			return "Expecting ',' delimiter", p.i, false
		}
		comma := p.i
		p.i++
		p.ws()
		if p.i < len(p.s) && p.s[p.i] == ']' {
			return "Illegal trailing comma before end of array", comma, false
		}
	}
}
