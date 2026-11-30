# Hints

## General

- The `markdown` exercise requires parsing a subset of Markdown syntax into valid HTML strings.
- Because this is a refactoring exercise, your goal is to clean up, restructure, and improve the clarity and maintainability of the parser while adhering strictly to the exercise contract.

## Contract Walkthrough for Selected Cases

The specification defines clear boundaries for inline styling and block-level container tags. Three canonical cases illustrate the baseline parsing behavior:

### 1. Normal Text as a Paragraph (`test_parses_normal_text_as_a_paragraph`)
- **Input:** `"This will be a paragraph"`
- **Expected Output:** `"<p>This will be a paragraph</p>"`
- **Rule & Mechanism:** Lines that do not begin with header sigils (`#`) or list markers (`* `) are categorized as paragraph text. They must be enclosed within `<p>...</p>` tags.

### 2. Parsing Italics (`test_parsing_italics`)
- **Input:** `"_This will be italic_"`
- **Expected Output:** `"<p><em>This will be italic</em></p>"`
- **Rule & Mechanism:** Underscore delimiters (`_text_`) signify emphasized (italic) text and map to `<em>text</em>`. Because the input line is not a header or list item, it is wrapped in `<p>...</p>`, with the inline substitution occurring within the block.

### 3. Parsing Bold Text (`test_parsing_bold_text`)
- **Input:** `"__This will be bold__"`
- **Expected Output:** `"<p><strong>This will be bold</strong></p>"`
- **Rule & Mechanism:** Double underscore delimiters (`__text__`) signify strong (bold) text and map to `<strong>text</strong>`. Like italics, this inline style is rendered inside an enclosing `<p>...</p>` container.

## Decision Table

| Input Condition | Detected Block Type | Inline Transformations Applied | Resulting HTML Output |
|---|---|---|---|
| Plain text without `#` or `* ` | Paragraph block (`<p>...</p>`) | None | `"<p>This will be a paragraph</p>"` |
| Text enclosed by single `_..._` | Paragraph block (`<p>...</p>`) | `_..._` &rarr; `<em>...</em>` | `"<p><em>This will be italic</em></p>"` |
| Text enclosed by double `__...__` | Paragraph block (`<p>...</p>`) | `__...__` &rarr; `<strong>...</strong>` | `"<p><strong>This will be bold</strong></p>"` |
| Text with mixed `_..._` and `__...__` | Paragraph block (`<p>...</p>`) | Multiple inline replacements | `"<p>...<em>...</em>...<strong>...</strong>...</p>"` |
| Line starting with `1` to `6` `#` and space | Header (`<h1>` to `<h6>`) | None (`<p>` tags omitted) | `"<h{N}>Heading Text</h{N}>"` |
| Contiguous lines starting with `* ` | Unordered list (`<ul><li>...</li></ul>`) | Inline styling within `<li>` | `"<ul><li>Item 1</li><li>Item 2</li></ul>"` |

## Subtle Contract Nuances and Ordering

1. **Inline Delimiter Precedence (Bold vs. Italic):**
   - In Markdown, `__` (bold) and `_` (italic) share the underscore character. If an implementation naively searches or replaces single underscores `_` before double underscores `__`, it will break bold formatting by matching the outer underscores first.
   - **Ordering Requirement:** Bold tokens (`__...__`) must be evaluated or replaced before italic tokens (`_..._`), or parsed using distinct, non-overlapping regular expression boundaries.

2. **Block Container Transitions:**
   - Contiguous lines starting with `* ` must be grouped into a single parent `<ul>...</ul>` element.
   - When encountering a non-list line after list items, the parser must close the `</ul>` container before opening a subsequent paragraph or header block.

3. **Behavior Left Unspecified by the Contract:**
   - **Escaping:** The specification does not define backslash escaping (such as `\_` or `\#`). You do not need to implement escaping logic.
   - **Alternative Delimiters:** Asterisk delimiters (`*italic*` or `**bold**`) and combined triple delimiters (`***bold italic***`) are not part of the exercise test suite.
   - **Complex Structures:** Nested lists, blockquotes, multi-paragraph list items, and multiline raw HTML tags are outside the exercise contract.
   - Adhere strictly to the tested canonical cases and avoid adding unrequested parsing rules or custom error handling.
