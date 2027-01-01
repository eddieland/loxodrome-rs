# Load in this shell with: lox-rs completion fish --text | source
function __lox_rs
    set -l before (commandline -opc)
    set -l current (commandline -ct)
    RUNNER (count $before) $before[2..-1] "$current"
end
complete -c lox-rs -a '(__lox_rs)'
