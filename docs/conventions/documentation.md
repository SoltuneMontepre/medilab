# Documentation conventions

How documents in `docs/` are written and formatted. These rules apply to people and agents alike.

## Writing rules

- **Language.** English. Domain terms are defined once and used consistently.
- **Target design, not current code.** The system is being rebuilt. Describe what the system should do, not what the existing implementation does. Do not carry over legacy names, states, field names or limitations unless asked.
- **Do not guess.** Do not invent behaviour, dependencies or module boundaries to fill a gap. Where the owner has not decided, add the question to `questions/<topic>.md` at the repository root instead of choosing silently, ending with the user story or shared requirement IDs it blocks, such as `(blocks US-AD13)` or `(blocks SH-05)`. Documents do not contain open questions. When you make a design choice the owner did not state, say so in your reply so it can be checked.
- **Say what was and was not checked.** Report what you read and ran. Do not claim a diagram renders, a link works or a behaviour is verified unless you checked it.
- **Stay in scope.** A module document says only what belongs to that module. The module split and each module's purpose are described once, in [functional/index.md](../functional/index.md). Requirements shared by all modules live in [functional/shared.md](../functional/shared.md).

## Indexes

Each folder in `docs/` has an index (`readme.md`, or `functional/index.md`) that lists every document in it with a one-line summary. `docs/readme.md` links only to these indexes. When you add, rename or remove a document, update the index of its folder in the same change.

## Module documents

Each module has an overview and one feature document per actor:

```text
functional/<module>/overview.md
functional/<module>/features/<actor>.md
```

The overview explains the module and links to the actor documents.

## Assistant content

The [assistant](../specs/assistant.md#application-guide-and-help) does not read `docs/`. It answers from content written from these documents and from the screens, kept in `src/core/modules/sol_assistant/data/`. That content is outdated the moment its source changes, and the assistant then tells people the old rule. So a change to a document or a screen updates the content that describes it in the same change.

| When this changes | Update |
| --- | --- |
| What a document type is, its Vietnamese term, its statuses or its code format; the flow of an area; the words people use for it | The area's part in `data/guide/<module>/`, and `data/guide/index.json` when a part, a category or a keyword is added, renamed or removed |
| What a role does or is answerable for | The role's guide in `data/guide/roles/`, and the profile's default categories in `data/guide/index.json` |
| A rule or a procedure of an actor's feature document, a business rule or a shared requirement | The help topics written from it in `data/help/`, and `data/help/index.json` |
| An alternative or exception flow, what the system does by itself in it, or the ways out a person has | The situation's guide in `data/situations/`, and `data/situations/index.json` |
| A menu, a screen, a tab, a field or a button a person uses, or the conditions under which a button shows | The document type's entries in `data/howto/`, and `data/howto/index.json` |
| A glossary term | The vocabulary of the guide part that uses it |

- **Find what to update by its source.** Each help topic and situation ends with the documents it was written from, and its index entry lists them in `sources`: search the indexes for the path of the document being changed.
- **Checked on the pull request.** When a pull request changes a document that a help topic or a situation names in `sources` and none of those files, `assistant-content` in [ci-core](../infrastructure/pipelines.md#ci-core) fails and lists them. When none needs to change, say why on a line of the pull request's description: `Assistant content: <why>`.
- **Same rules as the documents.** The content states only what the documents and the screens say. A gap in the documents is a question in `questions/<topic>.md`, not a guess in the content.
- **Operations follow too.** When a change adds something a person can do on a screen and the assistant should do it as well, add its operation; until then the how-to entry guides the person to the screen. When an operation is added for something a how-to entry describes, the entry stays: the assistant's load check marks it as done by an operation.
- **A new feature** adds its part or its statements to the guide, its help topics, its situations and its how-to entries with the feature, as it adds its documents.
- **Inventory** is left out of the assistant while it is [out of scope](../business/module-boundaries.md#menus): its content is tagged with its module and not loaded.

## Document format

- One topic per file; the first line is `# Title`.
- User stories use IDs and the form "As a <actor>, I want <goal>, so that <benefit>": `US-C` customer, `US-S` sales, `US-A` accountant, `US-AD` administrator, `US-SD` sample delivery staff, `US-T` tester, `US-HD` head of department, `US-LH` lab head, `US-SUB` subcontractor, `US-SK` storekeeper, `US-TL` team lead. Numbers continue across modules, so one actor's stories in two modules never share an ID.
- Story IDs are permanent. A new story takes the next unused number of its prefix, wherever it is placed; a removed story's ID is never reused; existing stories are never renumbered. Feature headings list the IDs they cover, such as (US-SK02, US-SK12).
- Each feature has rules in a table, acceptance criteria as a list, and a state diagram when something has states.
- Shared requirements use `SH-nn` IDs and are referred to by ID from module documents.
- Diagrams are Mermaid in fenced code blocks. A diagram of the capstone report in `reports/` may instead be a draw.io file with a script that writes its picture, as its folder's readme says.
- End a document with **Related documents**.
- Use relative links, and check them after moving or renaming a file.
