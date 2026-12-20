// Independent Rust token comparison. Never compiles or runs the supplied text.
use proc_macro2::{TokenStream, TokenTree};
use std::io::{self, Read, Write};

// proc_macro2 converts doc comments to synthetic #[doc = ...] attributes.
// Ignore only generated attributes whose own source span is a comment.
fn ordinary(stream: TokenStream) -> Vec<TokenTree> {
    let mut tokens = stream.into_iter().peekable();
    let mut out = Vec::new();
    while let Some(t) = tokens.next() {
        if matches!(&t, TokenTree::Punct(p) if p.as_char() == '#') {
            let text = t.span().source_text().unwrap_or_default();
            if text.starts_with("//") || text.starts_with("/*") {
                if matches!(tokens.peek(), Some(TokenTree::Punct(p)) if p.as_char() == '!') {
                    tokens.next();
                }
                assert!(matches!(tokens.next(), Some(TokenTree::Group(_))));
                continue;
            }
        }
        out.push(t);
    }
    out
}

fn equal(a: TokenStream, b: TokenStream) -> bool {
    use TokenTree::*;
    let mut y = ordinary(b).into_iter();
    for x in ordinary(a) {
        match (x, y.next()) {
            (Group(l), Some(Group(r))) if l.delimiter() == r.delimiter()
                && equal(l.stream(), r.stream()) => {}
            (Punct(l), Some(Punct(r))) if l.as_char() == r.as_char()
                && l.spacing() == r.spacing() => {}
            (Ident(l), Some(Ident(r))) if l == r => {}
            (Literal(l), Some(Literal(r))) if l.to_string() == r.to_string() => {}
            _ => return false,
        }
    }
    y.next().is_none()
}

fn read_text(input: &mut impl Read) -> io::Result<String> {
    let mut n = [0; 4];
    input.read_exact(&mut n)?;
    let mut data = vec![0; u32::from_le_bytes(n) as usize];
    input.read_exact(&mut data)?;
    Ok(String::from_utf8(data).unwrap())
}

fn main() {
    let mut input = io::stdin().lock();
    while let Ok(a) = read_text(&mut input) {
        let b = read_text(&mut input).unwrap();
        let status = match (a.parse::<TokenStream>(), b.parse::<TokenStream>()) {
            (Ok(x), Ok(y)) => if equal(x, y) {"ok"} else {"different"},
            _ => "unparsed",
        };
        println!("{status}");
        io::stdout().flush().unwrap();
    }
}
