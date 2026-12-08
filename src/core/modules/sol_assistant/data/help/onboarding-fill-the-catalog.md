# How does onboarding fill the catalogue?
Keywords: onboarding, fill catalog, master data from sources, collection run, trusted source, organisation, sector, scope file, list of accredited tests, BoA, thu thập, lượt thu thập, nguồn tin cậy, danh mục, tổ chức
Onboarding fills the laboratory's master data from public data that trusted sources publish, such as the organisation search of the Bureau of Accreditation (BoA). It proposes records; nothing becomes master data until an administrator accepts it. It never touches test requests, samples or results.

1. Create a collection run and pick the laboratory's organisation from those the sources list. Search by name or accreditation number, such as `VILAS 001`; the company's tax ID and name suggest it.
2. Choose the sectors the laboratory tests in: food, cosmetics, pharmaceuticals or environment.
3. Optionally upload the laboratory's list of accredited tests, a PDF with text of at most 10 MB as BoA issues it. It must name the same certificate as the organisation.
4. Start the run. It works in the background, one run at a time, and shows the pages fetched and records staged rising. You are notified when it ends: done, failed or cancelled.

The run stages the organisation's certificates and scope, what the sources list for the sectors, and the rows of the scope file as scope lines with suggested parameters. Each staged record shows the page it came from. A record already staged with the same values is not staged again; with other values it is staged as an update.

Then review the staged records.

Source: docs/functional/onboarding_module/overview.md, docs/functional/onboarding_module/features/admin.md
