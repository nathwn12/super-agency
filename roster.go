package main

import (
	"crypto/sha256"
	"errors"
	"sort"
	"strings"
)

func roster(ready int, run string, capacity int) (Obj, error) {
	if ready < 1 || strings.TrimSpace(run) == "" || capacity < 3 || capacity > 30 {
		return nil, errors.New("Need ready work, stable run ID and 3..30 confirmed total slots")
	}
	managers := min(4, min((ready+7)/8, (capacity-1)/2))
	leaves := min(ready, capacity-1-managers)
	words := strings.Fields("Ash Birch Cedar Dove Elm Finch Gale Hawk Iris Jade Kite Lark Moss Nova Oak Pine Quartz Reed Sage Tide Vale Wren Yew Zephyr Coral Dune Ember Frost Grove Hazel Indigo Juniper Flint")
	pool := append([]string{}, words[:capacity]...)
	sort.Slice(pool, func(i, j int) bool {
		a := sha256.Sum256([]byte(run + "|" + pool[i]))
		b := sha256.Sum256([]byte(run + "|" + pool[j]))
		return string(a[:]) < string(b[:])
	})
	idx := 0
	next := func() string { s := pool[idx]; idx++; return s }
	lead := next()
	teams := Obj{}
	for i := 0; i < managers; i++ {
		members := Arr{}
		for j := i; j < leaves; j += managers {
			members = append(members, next())
		}
		name := next()
		teams = append(teams, KV{name, members})
	}
	return Obj{{"lead", lead}, {"teams", teams}}, nil
}
