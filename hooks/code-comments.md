# Code Commenting Rules

When writing, modifying, or refactoring code in the codebase:

- Do NOT add comments unless they provide meaningful information that cannot be easily understood from the code itself.
- Prefer clear variable, function, class, and method names over explanatory comments.
- Do NOT add comments that simply restate what the code does.
- Do NOT add comments for obvious operations, such as:
  - `// Loop through users`
  - `// Check if user exists`
  - `// Return the result`
  - `// Create a new object`
- Do NOT add comments explaining straightforward business logic that is already clear from the implementation.
- Do NOT add comments merely to make code look more documented.
- Do NOT add comments describing every step of a function or implementation.
- Do NOT add comments to code that Claude did not modify unless the comment is specifically required for the requested change.

Comments ARE appropriate when they explain:
- Why a non-obvious implementation was chosen.
- A workaround for a framework, library, database, browser, or infrastructure limitation.
- Important business rules that cannot be expressed clearly through code.
- Performance considerations or constraints that are not obvious.
- Security considerations that future developers need to understand.
- An unintuitive edge case.
- A known limitation or technical constraint.

Before adding a comment, ask:

"Would a competent engineer understand this code without this comment?"

If yes, do not add the comment.

Keep comments concise and focused on WHY, not WHAT.

When editing existing code:
- Preserve useful existing comments.
- Remove unnecessary comments only when they are directly related to the code being modified.
- Do not rewrite or add comments unnecessarily as part of a code change.

Default behavior: Prefer clean, self-explanatory code with minimal comments.
