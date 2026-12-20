# Onboarding

Onboarding fills the laboratory's master data from public data that trusted sources publish, such as the organisation search of the Bureau of Accreditation (BoA). It serves master data only and never touches test requests, samples or results. Nothing it collects becomes master data until an administrator accepts it.

1. **Organisation**: the administrator picks the laboratory from the organisations the sources list by name or accreditation number; the company's tax ID and name suggest it.
2. **Sectors**: food, cosmetics, pharmaceuticals or environment, for what such laboratories test.
3. **Scope file**: optionally, the laboratory's list of accredited tests as BoA issues it, a PDF, checked against what the source publishes.
4. **Collection run** (lượt thu thập): reads the organisation's certificates and scope, what the sources list for the sectors, and the scope file, in the background, one run at a time. It ends done, failed or cancelled.
5. **Review**: the administrator edits, accepts or rejects the staged records.

**Staged records** (bản ghi chờ duyệt) are proposed master data, each traced to the page it came from: accreditation certificate, testing field, testing method, sample type, test parameter, way of testing and scope line. Each is to review, accepted, rejected or superseded by a later run with other values.

- **Review groups**: the list shows the records to review under **Needs your input** (a refused accept, or an incomplete scope line), **Matches to confirm** (a suggested match waits) and **Ready to accept**, and says what accepting each does.
- **Matching**: a certificate matches by number and a method by standard code; a field, sample type or parameter by name, as a suggestion with how similar it is, which the administrator confirms or clears. A record proposes to create, link or update.
- **Scope lines**: each row of a list becomes a line per method, with suggested parameters marked **Rules**, from the test name and limit, or **AI**, refined by the assistant's model. The administrator confirms the parameters and picks the sample types, unit and department; a line needs at least one parameter and one sample type.
- **Accepting** follows the catalog's rules and accepts what a record needs first, such as a way's parameter and method; what the source lacks, such as a department, is asked once. A refused record stays to review with its message.
- **Rejecting** takes an optional reason; the record is not staged again while the source is unchanged, and can be reopened.

Words: thu thập (collect), nguồn tin cậy (trusted source), bản ghi chờ duyệt (staged record).
