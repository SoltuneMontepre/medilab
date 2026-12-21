# Adding a method text

A demo testing method keeps the PDF of its text, as a laboratory keeps the standards it works under. Most standards (TCVN, ISO, SMEWW, AOAC) are sold, or their only free copy is an unofficial re-upload, so the public repository and the image carry only the freely distributable texts, bundled under `sol_demo/static/method_texts/`. The others are kept in a private store and attached when the demo is installed with the store's settings. The store also keeps the documents of the demo's accreditation, designation and environmental monitoring records, which belong to real organisations whose documents may not be passed on.

## The store

- The store is the `method-texts/` folder of the `medilab-filestore` bucket, which refuses every request without a key; Odoo's filestore and the laboratory files share the bucket under their own object keys. See [Architecture](../infrastructure/architecture.md#object-storage).
- `sol_demo/data/method_texts.json` lists every text: its file name in the store, its size and SHA-256, its path under the folder it is uploaded from, and the demo methods, under `methods`, or certificates, under `certificates`, it belongs to; a certificate's document also names its number, under `code`, and is attached only while the certificate keeps it.
- `sol_demo` reads the store when it seeds the demo on a fresh install: for each text in the list it downloads the object once, checks its SHA-256 and attaches it to each of its methods and certificates that has no file yet. A record with a file, bundled or uploaded by hand, keeps it. An upgrade does not seed again, so an installed database gets the texts at its next reset or from `task method-texts:attach`.
- The settings are `METHOD_TEXTS_ADDRESS`, `METHOD_TEXTS_BUCKET`, `METHOD_TEXTS_ACCESS_KEY` and `METHOD_TEXTS_SECRET_KEY`, with `METHOD_TEXTS_REGION` when the store is not in `us-east-1`; see [Secrets](../infrastructure/secrets.md#doppler-config). Without all four the demo installs without these texts and logs nothing, as on a contributor's machine and in CI. A store that cannot be reached or refuses the key leaves them empty with one warning; a text missing from the store is skipped.
- Production's upgrade Job gets them from the `infra` config through the `method-texts` Secret, so [`cd-reset`](../infrastructure/pipelines.md#cd-reset) installs the demo with them.
- A local demo is installed without them, since [local setup](setting-up.md#local-demo-setup) passes no credentials. `task method-texts:attach` runs the same seeding on this checkout's local database, in a one-off Odoo container that gets the settings from `infra` and is removed when it ends; `DATABASE=<name>` names another database.
- The texts are shown only in the testing method and certificate forms, which only internal users can open; portal and public users cannot read testing methods, certificates or their attachments.

## Steps

1. **Check the licence.** Never add a copy whose terms forbid passing it on, such as one stamped "not for redistribution" or licensed to a named company. A freely distributable text, such as a regulation from the Official Gazette or an ASEAN method, is bundled instead, under `sol_demo/static/method_texts/` with its `document_file` in `data/sol_laboratory/testing_method.xml` and its source in `static/legal_records/sources.md`.
2. **Put the PDF** under `.local/method-texts/`, which Git ignores, in a folder of its own, such as `.local/method-texts/TCVN-6492-2011/TCVN-6492-2011-vi.pdf`.
3. **List it** in `sol_demo/data/method_texts.json`: the file name it gets in the store and in Odoo, letters, digits, dots and hyphens ending in `.pdf`; its size and SHA-256 (`sha256sum` or `Get-FileHash -Algorithm SHA256`, in lowercase); its path under `.local/method-texts/`; and the XML ids of its demo methods or certificates.
4. **Upload it** with `task method-texts:upload`, logged in to Doppler with read access to `infra`. It refuses a file whose size or hash differs from the list and uploads only the texts the store lacks or holds with another hash. `SOURCE=<folder>` reads another folder.
5. **Check the store** with `task method-texts:check`: it reads every text with the key, compares its hash, and fails unless a request without a key is refused.
6. **Commit the list** with the change that needs the text, never the PDF. Production's demo methods get it at the next [`cd-reset`](../infrastructure/pipelines.md#cd-reset); a local database with `task method-texts:attach`.

## Rules

- A paid or not redistributable text never enters the repository, an image, a public bucket, a CI artifact or a log.
- The tasks print neither the store's address nor its key, and nothing that reads the store prints them either.
- `dev` and CI never hold the store's settings.
