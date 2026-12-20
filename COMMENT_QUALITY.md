# Which comments earn their place?

**Ask what a caller would get wrong if this comment disappeared.** A documented error condition, unit or ownership rule can change how someone calls an API. “This will help users” gives them no decision to make. A documentation marker alone says where text will appear, not whether it belongs there.

## Evidence behind the rule

“Slop” is informal shorthand here. The relevant literature studies comment quality, redundancy, consistency and usefulness. There is no reliable authorship test in this project. A human can write an empty comment and a model can write a useful one.

- **Information gain.** The [C++ Core Guidelines, NL.1 and NL.2](https://isocpp.github.io/CppCoreGuidelines/CppCoreGuidelines#nl1-dont-say-in-comments-what-can-be-clearly-stated-in-code) distinguish intent from information the code already expresses. The [Linux kernel guidance on commenting](https://docs.kernel.org/process/coding-style.html#commenting) specifically warns that even formatted API documentation can repeat a signature. Both inform the default to omit narration.
- **Context matters.** The [empirical taxonomy of inline comment smells](https://link.springer.com/article/10.1007/s10664-023-10425-5) identified 11 categories, examined eight Java and Python projects and surveyed 41 practitioners. Some respondents saw legitimate exceptions. Its findings help identify warning signs, but they do not establish an error rate for Rust or C++. A reason for a non-obvious invariant can be valuable even when the user wants no new inline prose.
- **Audience and placement.** [LLVM coding standards](https://llvm.org/docs/CodingStandards.html#commenting) distinguish intent from step-by-step mechanics and describe project expectations for API docs. The [Rust Reference](https://doc.rust-lang.org/reference/comments.html#doc-comments) explains which comments become attributes on an item or its parent. [Doxygen documentation blocks](https://www.doxygen.nl/manual/docblocks.html) and [parameter commands](https://www.doxygen.nl/manual/commands.html#cmdparam) similarly associate documentation with declarations. Valid syntax and a matching parameter name are useful checks, but an empty tag can satisfy the syntax.
- **Caller obligations.** The [Rust API Guidelines](https://rust-lang.github.io/api-guidelines/documentation.html#function-docs-include-error-panic-and-safety-considerations-c-failure) recommend naming error and panic conditions and explaining what callers must guarantee for unsafe operations. The [rustdoc guide](https://doc.rust-lang.org/rustdoc/how-to-write-documentation.html) also values examples and concise summaries. The opt-in crt filter covers only a subset of legitimate documentation.
- **Truthfulness.** A [study of generated comments and test execution](https://arxiv.org/abs/2406.14836) found demonstrable inaccuracies even in fluent descriptions. The paper reports roughly one in five for its best-performing model on its sample. That number is specific to the study. It cannot predict the accuracy of an individual comment. Treat claims such as “never allocates” or “thread safe” as assertions needing evidence.
- **Coverage and quality differ.** [Patil, Tirodkar and Gatfane, Eval4NLP 2025](https://aclanthology.org/2025.eval4nlp-1.4/) evaluate quality and sufficiency at the statement level. Counting comments or measuring their length alone misses both repetitive prose and important omissions.
- **Operational text.** Some comment-shaped strings affect tooling. For example, [ClangFormat recognizes formatting switches](https://clang.llvm.org/docs/ClangFormatStyleOptions.html#disabling-formatting-on-a-piece-of-code). These need a separate, exact exception. They are not evidence of API documentation quality.

## A practical review rubric

| Warning sign | Example to omit | Better decision |
| --- | --- | --- |
| Narrating syntax | `// Increment count` above `++count` | Leave the expression alone. |
| Repeating the signature | `/// Gets the user ID.` on `get_user_id` | If a missing ID has special behavior, document the actual result. |
| Generic reassurance | `/// This will help users handle errors.` | State which input fails and what is returned, if verified. |
| Unsupported guarantee | `/// Always thread safe.` | Check the synchronization contract. Omit the claim without evidence. |
| Empty structure | `@param size The size.` or a bare `# Safety` | Give the unit, valid range or caller obligation, or drop it. |
| Implementation diary | `// Updated by the assistant to be cleaner.` | Keep edit history in version control. |
| Placeholder or abandoned code | `// TODO improve later` or a disabled old loop | Track actual work separately. Do not invent tasks. |
| Stale or misleading | Describes a null return on a function that now throws | Resolve the discrepancy before documenting behavior. |
| Decorative bulk | Banners, numbered steps and repeated summaries | Use clear names and structure. |

A short sentence can be sufficient. For example, `/// Returns None when the slice is empty.` gives a caller a reason to branch. `/// This will help process slices.` does not. Before writing the first sentence, verify the behavior from the actual API, tests or specification. If the task permits no documentation, generate neither.

## How crt applies this

1. **Before generation**, the host requests a short rule with no source. The default asks for no new comments or docstrings and preserves existing comments during unrelated edits. An explicit `api_docs` exception permits verified caller-facing facts only. The agent must use the code or specification to check truthfulness.
2. **For optional cleanup**, the model and Tree-sitter must agree about comment boundaries. With `allow: ["api_docs"]`, crt checks placement, declaration visibility where available, parameter names, obvious return-type conflicts and a narrow set of English contract patterns. It rejects generic filler and detached markers. Settings apply to one request. They do not authorize a future task.
3. **During review**, inspect what survived and what was dropped. A matched pattern is a candidate for retention, not proof of necessity. A plausible but false condition can pass. Legitimate examples, inner module docs, private APIs, non-English text, long wrapped prose and Doxygen trailing-member syntax may be missed. A mixed block can be removed as one span. Use the editor's **Keep** option or avoid automated cleanup when these matter.

The explicit cleanup command removes all verified comments by default, including meaningful ones. “Removed” is a requested transformation, not a judgment that the original was low quality. Training labels guide cleanup and never enter the model prompt. No post-generation pass can recover tokens already spent.
