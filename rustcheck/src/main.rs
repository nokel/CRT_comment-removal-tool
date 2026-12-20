// Second opinion for Rust source that Tree-sitter cannot parse cleanly.
// This accepts text on stdin only. It never expands macros or runs a compiler.
use std::io::{self, Read};
fn main() {
    let mut src = String::new();
    if io::stdin().read_to_string(&mut src).is_err() || syn::parse_file(&src).is_err() {
        std::process::exit(1);
    }
}
