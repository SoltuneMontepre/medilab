# Assistant questions

- **Module.** Decided: the assistant is its own optional module, `sol_assistant`, built on top of the other modules and holding all of its code, its operations included.
- **How it reaches MediLab.** Decided: through operations the Assistant module declares itself, not through an MCP server or Odoo's external API. Odoo 20 Community ships no MCP server, and one built on the external API would open every model and method.
- **Model.** Decided: Claude Haiku 4.5 on Amazon Bedrock, with the model a setting.
- **What is sent.** Decided: the model receives what the person reads, customer details included, through the global inference profile.
- **Signing.** Decided: the assistant never signs; it opens the document's signing dialog for the person.
- **Changes that ask.** Decided: a change that affects someone else, and a request that is not plain enough, ask in every mode; the change is shown as what it changes, with **Do it** and **Wait**.
- **Who uses it.** Decided: every internal user, in any mode.
- **Where.** Decided: the web and Medilab Mobile.
- **Conversations.** Decided: a person has several conversations with a history, kept 90 days and read only by their owner; an assistant log lists the actions.
- **Records in a message.** Decided: the record the person has open is attached to their message as a tag they can remove, and `@` tags any record they may read, by code, number or name, and any person of the laboratory they may read or assign work to.
- **Limits.** Decided: a daily limit per person, with another for a chosen person, and a daily limit for the laboratory, all settings.
- **Daily summary.** Decided: on for heads of department and the Lab Head, off for everyone else.
- **Credentials.** Decided: an Amazon Bedrock API key, `BEDROCK_API_KEY`, with `BEDROCK_REGION`, in the Doppler `dev` and `infra` configs.
- **Key for production.** Decided: the API key is kept for now, without an IAM user, since the installation is a demonstration.
- **Region.** Decided: the calls go to Singapore, `ap-southeast-1`, as `BEDROCK_REGION`.
- **Default limits.** Decided: 500,000 tokens a day for a person and 10,000,000 for the laboratory, both settings an administrator changes.
- **A change left waiting.** Decided: it stays as long as its conversation, so at most the retention period.
- **Onboarding.** Decided: Onboarding asks the assistant's model for its suggested parameters where the Assistant is installed, without depending on it, and has no key of its own; the assistant reads Onboarding's runs and staged records and changes none.
- **Schedule changes on a phone.** Decided: the phone's list of each booking's slot before and after is enough to confirm the moves of a plan revision.
- **Indexing files.** Open: the assistant reads the text Odoo indexed for a file, and no MediLab module installs Odoo's `attachment_indexation`, which indexes PDF, Word, Excel, PowerPoint and OpenDocument files. Should the Assistant depend on it, so that these files can be read wherever the Assistant is installed?
- **Length of a file's text.** Open: the assistant gives a file's whole indexed text, which Odoo does not shorten, so a long document can be more than the model reads in one turn. Should there be a longest text, and how long?

## Related documents

- [Shared technical features](../docs/functional/shared.md)
- [Assistant spec](../docs/specs/assistant.md)
