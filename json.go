package main

import (
	"fmt"
	"math/big"
	"strconv"
	"strings"
)

type KV struct {
	K string
	V any
}
type Obj []KV
type Arr []any

func jsonQuote(s string, ensureASCII bool) string {
	var b strings.Builder
	b.WriteByte('"')
	for _, r := range s {
		switch r {
		case '"':
			b.WriteString("\\\"")
		case '\\':
			b.WriteString("\\\\")
		case '\b':
			b.WriteString("\\b")
		case '\f':
			b.WriteString("\\f")
		case '\n':
			b.WriteString("\\n")
		case '\r':
			b.WriteString("\\r")
		case '\t':
			b.WriteString("\\t")
		default:
			if r < 0x20 {
				fmt.Fprintf(&b, "\\u%04x", r)
			} else if ensureASCII && r > 0x7e {
				if r <= 0xffff {
					fmt.Fprintf(&b, "\\u%04x", r)
				} else {
					r -= 0x10000
					fmt.Fprintf(&b, "\\u%04x\\u%04x", 0xd800+(r>>10), 0xdc00+(r&0x3ff))
				}
			} else {
				b.WriteRune(r)
			}
		}
	}
	b.WriteByte('"')
	return b.String()
}

func pyFloat(f float64) string {
	s := strconv.FormatFloat(f, 'g', -1, 64)
	if !strings.ContainsAny(s, ".eE") && !strings.Contains(s, "N") && !strings.Contains(s, "I") {
		s += ".0"
	}
	return s
}

func compactWrite(b *strings.Builder, v any, ascii bool) {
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
	case *OObj:
		b.WriteByte('{')
		for i, k := range x.keys {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(k, ascii))
			b.WriteString(": ")
			compactWrite(b, x.vals[k], ascii)
		}
		b.WriteByte('}')
	case []any:
		b.WriteByte('[')
		for i, e := range x {
			if i > 0 {
				b.WriteString(", ")
			}
			compactWrite(b, e, ascii)
		}
		b.WriteByte(']')
	case map[string]any:
		keys := make([]string, 0, len(x))
		for k := range x {
			keys = append(keys, k)
		}
		sortStrings(keys)
		b.WriteByte('{')
		for i, k := range keys {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(k, ascii))
			b.WriteString(": ")
			compactWrite(b, x[k], ascii)
		}
		b.WriteByte('}')
	case float64:
		b.WriteString(pyFloat(x))
	case Arr:
		b.WriteByte('[')
		for i, e := range x {
			if i > 0 {
				b.WriteString(", ")
			}
			compactWrite(b, e, ascii)
		}
		b.WriteByte(']')
	case Obj:
		b.WriteByte('{')
		for i, kv := range x {
			if i > 0 {
				b.WriteString(", ")
			}
			b.WriteString(jsonQuote(kv.K, ascii))
			b.WriteString(": ")
			compactWrite(b, kv.V, ascii)
		}
		b.WriteByte('}')
	default:
		panic(fmt.Sprintf("json type %T", v))
	}
}

func compactJSON(v any, ascii bool) string {
	var b strings.Builder
	compactWrite(&b, v, ascii)
	return b.String()
}

func prettyWrite(b *strings.Builder, v any, level int) {
	prettyWriteStep(b, v, level, "  ")
}

func prettyWriteStep(b *strings.Builder, v any, level int, step string) {
	pad := func(n int) { b.WriteString(strings.Repeat(step, n)) }
	switch x := v.(type) {
	case Arr:
		if len(x) == 0 {
			b.WriteString("[]")
			return
		}
		b.WriteString("[\n")
		for i, e := range x {
			if i > 0 {
				b.WriteString(",\n")
			}
			pad(level + 1)
			prettyWriteStep(b, e, level+1, step)
		}
		b.WriteString("\n")
		pad(level)
		b.WriteByte(']')
	case Obj:
		if len(x) == 0 {
			b.WriteString("{}")
			return
		}
		b.WriteString("{\n")
		for i, kv := range x {
			if i > 0 {
				b.WriteString(",\n")
			}
			pad(level + 1)
			b.WriteString(jsonQuote(kv.K, false) + ": ")
			prettyWriteStep(b, kv.V, level+1, step)
		}
		b.WriteString("\n")
		pad(level)
		b.WriteByte('}')
	default:
		compactWrite(b, v, false)
	}
}

func prettyJSON(v any) string {
	var b strings.Builder
	prettyWrite(&b, v, 0)
	return b.String()
}

func round3(x float64) float64 {
	r := new(big.Rat).SetFloat64(x)
	if r == nil {
		return x
	}
	r.Mul(r, big.NewRat(1000, 1))
	q, rem := new(big.Int).QuoRem(r.Num(), r.Denom(), new(big.Int))
	two := new(big.Int).Abs(rem)
	two.Lsh(two, 1)
	cmp := two.Cmp(r.Denom())
	if cmp > 0 || (cmp == 0 && q.Bit(0) == 1) {
		if rem.Sign() < 0 {
			q.Sub(q, big.NewInt(1))
		} else {
			q.Add(q, big.NewInt(1))
		}
	}
	f, _ := new(big.Rat).SetFrac(q, big.NewInt(1000)).Float64()
	return f
}
func jsonIndent1(v any) string {
	var b strings.Builder
	prettyWriteStep(&b, v, 0, " ")
	return b.String()
}
