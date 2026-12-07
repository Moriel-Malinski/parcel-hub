# Your own carriers

Put carrier files here that are just for you (for example a local courier,
or one that needs a private API). Start from `server/carriers/_template.py`.

- Files here are **kept when you update** ParcelHub and are **not uploaded to GitHub**.
- A file here with the same `id` as a built-in carrier replaces the built-in one.
- Test it: `python -m server.carriers <tracking number>`

If your carrier could help others, consider sharing it: move it to
`server/carriers/` and open a pull request (see docs/CARRIERS.md).
