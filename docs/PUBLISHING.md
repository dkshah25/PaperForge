# Preparing a public release

1. Choose a repository/package name and a license you are entitled to grant. Check name
   availability before publishing; `paperforge-orchestrator` is a local project name only.
2. Resolve bundled skill redistribution permissions (THIRD_PARTY.md). If necessary remove
   their files and document how users supply their own compatible skill directories.
3. Test with a real, authorized repository and a chosen coding agent. Manually check source
   coverage, paper-to-code claims, citations, figures and the resulting audit reports.
4. Run the test suite with a complete TeX toolchain; build/install the wheel in a clean venv.
5. Keep API keys, research data, downloaded full texts, model weights and private logs out
   of Git. Review git status before committing; .paperforge/ is already ignored.
6. Document supported versions, known limitations and any unresolved issues. Do not present
   synthetic fixture tests as proof of scientific quality or benchmark accuracy.
7. Create the GitHub repository and push only when ready. This package has not been pushed,
   registered with a package index, or submitted to any journal.
