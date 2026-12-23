# Archiving this repository on Zenodo via GitHub

## Read this first: it makes a new record, it does not attach to the preprint

Enabling the GitHub integration on this repository mints **its own DOI** when you
publish a GitHub release. It does **not** connect the code to
[record 25333960](https://zenodo.org/records/25333960). You end up with two
records:

| | what it is | how it is made |
|---|---|---|
| `10.5281/zenodo.25333960` | the preprint, TTL and engine | manual deposit, already published |
| new DOI | the software release | GitHub release, once enabled |

That split is correct practice — a paper and its software are separately
citable objects — but it only makes sense if you **link them both ways**, which
the integration will not do on its own. `.zenodo.json` in this repository
declares `isSupplementTo` pointing at the preprint, so the code→paper edge is
handled. The paper→code edge you have to add by hand; see step 6.

## Why this could not be done for you

The linking step is an interactive OAuth flow: Zenodo redirects you to GitHub,
you authenticate there, and you consent to permissions. There is no API for it —
`/api/github/repository` returns 404, and a Zenodo personal access token does not
help because the grant lives on the GitHub side.

Zenodo requests, on your GitHub account:

- **Public repository webhooks and services (admin)** — so it can install a
  release webhook, but only on repositories where you explicitly enable it
- **Organisations and teams (read-only)** — for org repos you administer
- **Repository collaborators (read-only)** — to check you may enable it

Nothing can be enabled on your account without you clicking through that consent.

## Steps

1. **Log in** at [zenodo.org/account/settings/linkedaccounts/](https://zenodo.org/account/settings/linkedaccounts/)
2. **Connect** — click *Connect* beside **GitHub**, authenticate, consent
3. **Enable the repo** — go to
   [zenodo.org/account/settings/github/](https://zenodo.org/account/settings/github/)
   and flip the switch on
   `TrevorGankarch/Machine-Encoded-Care-An-Ontology-of-UPS-Best-Management-Practices`.
   Zenodo installs a webhook; if the repo does not appear, it is usually the
   organisation-membership check, not a bug
4. **Publish a release** —
   [releases/new](https://github.com/TrevorGankarch/Machine-Encoded-Care-An-Ontology-of-UPS-Best-Management-Practices/releases/new),
   tag **`v1.0.0`**. Zenodo archives on *release*, not on push — a tag alone does
   nothing
5. **Check the record** — it appears at
   [zenodo.org/deposit](https://zenodo.org/deposit) as a draft within a minute or
   two, then auto-publishes. Verify title, both authors, `GPL-3.0-or-later`,
   `Software` type, and the `isSupplementTo` link
6. **Link the preprint back** — edit record 25333960 and add the new software DOI
   under *Related identifiers* with relation **isSupplementedBy**. Do this in the
   web UI: the REST API silently drops metadata fields on that record while
   returning HTTP 200, which has already cost this project a scare

## `.zenodo.json` wins over `CITATION.cff`

Zenodo's own documentation:

> if you have a `.zenodo.json` file in the repository, **only** the
> `.zenodo.json`'s metadata will be taken into account

`CITATION.cff` is still what GitHub renders in its *Cite this repository* box, so
both are kept and they are deliberately consistent. If you change title, authors
or licence, **change both** — nothing checks this, and a silent divergence
between the two is exactly the kind of thing nobody notices.

## Versioning

Every subsequent release mints a **new DOI** under the same concept DOI. Bump the
version in three places together:

- the GitHub release tag
- `.zenodo.json` → `version`
- `CITATION.cff` → `version` and `date-released`
- `src/upsbmp/__init__.py` → `__version__`

## What the archived record will contain

The whole repository archive — code, ontology, tests, docs. **No observation
data**, because there is none in the repository to archive. That is deliberate;
see [DATA_ACCESS.md](DATA_ACCESS.md).
