package dispatch

import (
	"slices"
	"strings"
)

// Complete returns the fixed words that may follow words, the arguments typed
// after "subcult". They come from the command's metadata: the command itself
// is not run.
func (r *Registry) Complete(words []string) []string {
	cmd, typed, ok := r.Resolve(words)
	if !ok {
		return nil
	}
	return cmd.next(typed)
}

// next looks up what may follow typed in Values. A flag with an entry takes
// what that entry lists (nothing listed: any value); otherwise the entry is
// the one for the words typed so far without flags, or "*".
func (m Metadata) next(typed []string) []string {
	// bash splits --flag=value into three words.
	typed = slices.DeleteFunc(slices.Clone(typed), func(w string) bool { return w == "=" })
	if n := len(typed); n > 0 && strings.HasPrefix(typed[n-1], "-") {
		if values, ok := m.Values[typed[n-1]]; ok {
			return values
		}
	}
	var positional []string
	used := map[string]bool{}
	spaced := false // one word holding a space must not match a two-word key
	for i := 0; i < len(typed); i++ {
		if !strings.HasPrefix(typed[i], "-") {
			positional = append(positional, typed[i])
			spaced = spaced || strings.Contains(typed[i], " ")
			continue
		}
		name, _, joined := strings.Cut(typed[i], "=")
		used[name] = true
		if _, takesValue := m.Values[name]; takesValue && !joined {
			i++
		}
	}
	values, ok := m.Values[strings.Join(positional, " ")]
	if !ok || spaced {
		values = m.Values["*"]
	}
	var out []string
	for _, v := range values {
		if !used[v] {
			out = append(out, v)
		}
	}
	return out
}
