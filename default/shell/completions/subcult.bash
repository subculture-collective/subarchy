# shellcheck shell=bash
# bash completion for Subarchy's command line (ADR 0041, ADR 0046). The
# words come from the dispatcher's own inventory (`subcult commands`), so
# they include the actions compiled commands declare (`subcult app
# install`) as well as the subcult-<group>-<action> programs. Argument
# values come from `subcult complete`, which reads command metadata.
_subcult() {
  local cur=${COMP_WORDS[COMP_CWORD]} prefix=subcult route rest i quote typed value
  local -a next=() words=() values=()
  # One inventory per shell session: reading it starts every compiled command.
  if [[ -z ${_subcult_routes+set} ]]; then
    _subcult_routes=$(command subcult commands 2>/dev/null | awk -F'  +' 'NF > 1 { print $2 }')
  fi
  for ((i = 1; i < COMP_CWORD; i++)); do
    prefix+=" ${COMP_WORDS[i]}"
  done
  while read -r route; do
    [[ $route == "$prefix "* ]] || continue
    rest=${route#"$prefix "}
    next+=("${rest%% *}")
  done <<<"$_subcult_routes"
  ((COMP_CWORD == 1)) && next+=(commands help)
  COMPREPLY=()
  if ((${#next[@]})); then
    mapfile -t COMPREPLY < <(compgen -W "${next[*]}" -- "$cur" | sort -u)
  fi
  # The typed words go without their quotes; nothing in them is expanded.
  if ((COMP_CWORD > 1)); then
    words=("${COMP_WORDS[@]:1:COMP_CWORD-1}")
    mapfile -t values < <(command subcult complete "${words[@]//[\"\']/}" 2>/dev/null)
  fi
  # compgen -W would expand the values, so match and quote them here.
  quote=${cur:0:1}
  [[ $quote == [\"\'] ]] || quote=
  typed=${cur#"$quote"}
  [[ $quote == \' ]] || typed=${typed//\\/}
  for value in "${values[@]}"; do
    [[ $value == "$typed"* ]] || continue
    case $quote in
    \")
      value=${value//\\/\\\\}
      value=${value//\"/\\\"}
      value=${value//\$/\\\$}
      value=${value//\`/\\\`}
      ;;
    \') value=${value//\'/\'\\\'\'} ;;
    *) printf -v value '%q' "$value" ;;
    esac
    COMPREPLY+=("$value")
  done
  if ((!${#next[@]} && !${#COMPREPLY[@]})); then
    compopt -o filenames 2>/dev/null # quotes the names it inserts
    mapfile -t COMPREPLY < <(compgen -f -- "$cur")
  fi
}
complete -F _subcult subcult sub
