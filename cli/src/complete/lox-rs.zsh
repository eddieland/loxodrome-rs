# After compinit: source <(lox-rs completion zsh --text)
_lox_rs() {
    local -a hits rules
    hits=("${(@f)$(RUNNER "$((CURRENT-1))" "${words[@]:1}")}")
    # A rule wants an id after it.
    rules=("${(@M)hits:#*/}")
    hits=("${(@)hits:#*/}")
    if [[ -n "$rules[1]" ]]; then
        compadd -S '' -- "${rules[@]}"
    fi
    if [[ -n "$hits[1]" ]]; then
        compadd -- "${hits[@]}"
    elif [[ -z "$rules[1]" ]]; then
        _files
    fi
}
compdef _lox_rs lox-rs
