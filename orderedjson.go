package main

import (
	"fmt"
	"strconv"
	"strings"
	"unicode/utf16"
	"unicode/utf8"
)

// OObj is an insertion-ordered JSON object.
type OObj struct {
	keys []string
	vals map[string]any
}

func newOObj() *OObj { return &OObj{vals: map[string]any{}} }

func (o *OObj) Set(k string, v any) {
	if _, ok := o.vals[k]; !ok {
		o.keys = append(o.keys, k)
	}
	o.vals[k] = v
}
func (o *OObj) Get(k string) (any, bool) { v, ok := o.vals[k]; return v, ok }
func (o *OObj) Keys() []string           { return o.keys }
func (o *OObj) Len() int                 { return len(o.keys) }

func utf8ValidImpl(b []byte) bool { return utf8.Valid(b) }

type jparser struct {
	s   []byte
	pos int
}

func parseOrderedJSON(data []byte) (any, error) {
	p := &jparser{s: data}
	p.ws()
	v, err := p.value()
	if err != nil {
		return nil, err
	}
	p.ws()
	if p.pos != len(p.s) {
		return nil, fmt.Errorf("Extra data: line 1 column %d (char %d)", p.pos+1, p.pos)
	}
	return v, nil
}

func (p *jparser) ws() {
	for p.pos < len(p.s) {
		switch p.s[p.pos] {
		case ' ', '\t', '\n', '\r':
			p.pos++
		default:
			return
		}
	}
}

func (p *jparser) errf(msg string) error {
	return fmt.Errorf("%s: line 1 column %d (char %d)", msg, p.pos+1, p.pos)
}

func (p *jparser) value() (any, error) {
	if p.pos >= len(p.s) {
		return nil, p.errf("Expecting value")
	}
	switch c := p.s[p.pos]; {
	case c == '{':
		p.pos++
		obj := newOObj()
		p.ws()
		if p.pos < len(p.s) && p.s[p.pos] == '}' {
			p.pos++
			return obj, nil
		}
		for {
			p.ws()
			if p.pos >= len(p.s) || p.s[p.pos] != '"' {
				return nil, p.errf("Expecting property name enclosed in double quotes")
			}
			k, err := p.str()
			if err != nil {
				return nil, err
			}
			p.ws()
			if p.pos >= len(p.s) || p.s[p.pos] != ':' {
				return nil, p.errf("Expecting ':' delimiter")
			}
			p.pos++
			p.ws()
			v, err := p.value()
			if err != nil {
				return nil, err
			}
			obj.Set(k, v)
			p.ws()
			if p.pos < len(p.s) && p.s[p.pos] == ',' {
				p.pos++
				continue
			}
			if p.pos < len(p.s) && p.s[p.pos] == '}' {
				p.pos++
				return obj, nil
			}
			return nil, p.errf("Expecting ',' delimiter")
		}
	case c == '[':
		p.pos++
		arr := []any{}
		p.ws()
		if p.pos < len(p.s) && p.s[p.pos] == ']' {
			p.pos++
			return arr, nil
		}
		for {
			p.ws()
			v, err := p.value()
			if err != nil {
				return nil, err
			}
			arr = append(arr, v)
			p.ws()
			if p.pos < len(p.s) && p.s[p.pos] == ',' {
				p.pos++
				continue
			}
			if p.pos < len(p.s) && p.s[p.pos] == ']' {
				p.pos++
				return arr, nil
			}
			return nil, p.errf("Expecting ',' delimiter")
		}
	case c == '"':
		return p.str()
	case c == 't':
		if strings.HasPrefix(string(p.s[p.pos:]), "true") {
			p.pos += 4
			return true, nil
		}
	case c == 'f':
		if strings.HasPrefix(string(p.s[p.pos:]), "false") {
			p.pos += 5
			return false, nil
		}
	case c == 'n':
		if strings.HasPrefix(string(p.s[p.pos:]), "null") {
			p.pos += 4
			return nil, nil
		}
	case c == '-' || (c >= '0' && c <= '9'):
		start := p.pos
		if c == '-' {
			p.pos++
		}
		for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
			p.pos++
		}
		isFloat := false
		if p.pos < len(p.s) && p.s[p.pos] == '.' {
			isFloat = true
			p.pos++
			for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
				p.pos++
			}
		}
		if p.pos < len(p.s) && (p.s[p.pos] == 'e' || p.s[p.pos] == 'E') {
			isFloat = true
			p.pos++
			if p.pos < len(p.s) && (p.s[p.pos] == '+' || p.s[p.pos] == '-') {
				p.pos++
			}
			for p.pos < len(p.s) && p.s[p.pos] >= '0' && p.s[p.pos] <= '9' {
				p.pos++
			}
		}
		tok := string(p.s[start:p.pos])
		if isFloat {
			f, err := strconv.ParseFloat(tok, 64)
			if err != nil {
				return nil, p.errf("Expecting value")
			}
			return f, nil
		}
		n, err := strconv.ParseInt(tok, 10, 64)
		if err != nil {
			f, err2 := strconv.ParseFloat(tok, 64)
			if err2 != nil {
				return nil, p.errf("Expecting value")
			}
			return f, nil
		}
		return n, nil
	}
	return nil, p.errf("Expecting value")
}

func (p *jparser) str() (string, error) {
	p.pos++ // opening quote
	var b strings.Builder
	for p.pos < len(p.s) {
		c := p.s[p.pos]
		if c == '"' {
			p.pos++
			return b.String(), nil
		}
		if c == '\\' {
			p.pos++
			if p.pos >= len(p.s) {
				break
			}
			switch p.s[p.pos] {
			case '"', '\\', '/':
				b.WriteByte(p.s[p.pos])
				p.pos++
			case 'b':
				b.WriteByte('\b')
				p.pos++
			case 'f':
				b.WriteByte('\f')
				p.pos++
			case 'n':
				b.WriteByte('\n')
				p.pos++
			case 'r':
				b.WriteByte('\r')
				p.pos++
			case 't':
				b.WriteByte('\t')
				p.pos++
			case 'u':
				p.pos++
				r, err := p.hex4()
				if err != nil {
					return "", err
				}
				if utf16.IsSurrogate(r) && p.pos+1 < len(p.s) && p.s[p.pos] == '\\' && p.s[p.pos+1] == 'u' {
					p.pos += 2
					r2, err := p.hex4()
					if err != nil {
						return "", err
					}
					b.WriteRune(utf16.DecodeRune(r, r2))
					continue
				}
				b.WriteRune(r)
			default:
				return "", p.errf("Invalid \\escape")
			}
			continue
		}
		b.WriteByte(c)
		p.pos++
	}
	return "", p.errf("Unterminated string starting at")
}

func (p *jparser) hex4() (rune, error) {
	if p.pos+4 > len(p.s) {
		return 0, p.errf("Invalid \\uXXXX escape")
	}
	n, err := strconv.ParseUint(string(p.s[p.pos:p.pos+4]), 16, 32)
	if err != nil {
		return 0, p.errf("Invalid \\uXXXX escape")
	}
	p.pos += 4
	return rune(n), nil
}

// writeJSON renders Go values (OObj, []any, Obj, Arr, strings, numbers) as Python json.dumps does.
func writeJSON(b *strings.Builder, v any, ascii bool) {
	switch x := v.(type) {
	case nil:
		b.WriteString("null")
	case string:
		b.WriteString(jsonQuote(x, ascii))
	case bool:
		if x {
			b.WriteString("true")
		} else {
			b.WriteString("false")
		}
	case int:
		b.WriteString(strconv.Itoa(x))
	case int64:
		b.WriteString(strconv.FormatInt(x, 10))
	case float64:
		b.WriteString(pyFloat(x))
	case Obj:
		compactWrite(b, x, ascii)
	case Arr:
		compactWrite(b, x, ascii)
	case *OObj:
		b.WriteString("{")
		for i, k := range x.keys {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(k, ascii))
			b.WriteString(": ")
			writeJSON(b, x.vals[k], ascii)
		}
		b.WriteString("}")
	case []any:
		b.WriteString("[")
		for i, e := range x {
			if i > 0 {
				b.WriteString(", ")
			}
			writeJSON(b, e, ascii)
		}
		b.WriteString("]")
	case map[string]any:
		keys := make([]string, 0, len(x))
		for k := range x {
			keys = append(keys, k)
		}
		sortStrings(keys)
		b.WriteString("{")
		for i, k := range keys {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(k, ascii))
			b.WriteString(": ")
			writeJSON(b, x[k], ascii)
		}
		b.WriteString("}")
	default:
		b.WriteString("null")
	}
}

func sortStrings(s []string) {
	for i := 1; i < len(s); i++ {
		for j := i; j > 0 && s[j] < s[j-1]; j-- {
			s[j], s[j-1] = s[j-1], s[j]
		}
	}
}

func dumpsJSON(v any, ascii bool) string {
	var b strings.Builder
	writeJSON(&b, v, ascii)
	return b.String()
}
