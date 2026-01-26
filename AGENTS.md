Coding guidelines:
- Avoid catching exceptions. Catch exceptions when you have a specific handling scenario for a specific exception, you're a top-level runner and want to encapsulate exceptions to avoid crashing the thread
- Avoid comments. Strive to write self-explanatory code. Add comments only to explain the non-obvious intent
- Write tests: both unit and integration. Not too many, only test meaningful functionality. We don't want test maintenance to become a cost
- Add logging for key logical events
- Prefer pure functions: no global state, no side effects. Most functions should take arguments in and consistently return the output
- Run all the possible checks - linters, tests etc. - before commiting changes to the code. Only commit if everything passes
- Use the strictest possible settings in tools. E.g. all the ESLint rules you can think of, most stringent TypeScript compiler options. Avoid ever silencing or overriding warnings and violations
- Make small incremental changes. Commit early and often, but in self-contained understandeable chunks
