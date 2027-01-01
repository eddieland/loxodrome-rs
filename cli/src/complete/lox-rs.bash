# Load in this shell with: source <(lox-rs completion bash --text)
_lox_rs() {
    # Only profile suggestions are file names. Bash quotes those by itself and
    # adds / to directory matches.
    local candidate quoted=
    if [[ ${COMP_WORDS[COMP_CWORD-1]} == --profile ]]; then
        compopt -o filenames 2>/dev/null && quoted=yes
    fi
    COMPREPLY=()
    while IFS= read -r candidate; do
        # A key comes from a report, and could hold $(a command).
        [[ -n $quoted ]] || printf -v candidate '%q' "$candidate"
        COMPREPLY+=("$candidate")
    done < <(RUNNER "$COMP_CWORD" "${COMP_WORDS[@]:1}")
    # A rule wants an id after it.
    if [[ ${#COMPREPLY[@]} == 1 && ${COMPREPLY[0]} == */ ]]; then
        compopt -o nospace 2>/dev/null || :
    fi
}
complete -o default -F _lox_rs lox-rs
