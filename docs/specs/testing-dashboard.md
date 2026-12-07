# Testing dashboard

Stories: US-HD18, US-LH06

## Goal

Heads of department and the Lab Head read the laboratory's testing work for one period on one page: headline figures first, then charts, then the sample tests behind any figure, without leaving the page or losing the period they chose.

## Design

### Access and scope

- The dashboard opens from the Reporting menu of the Laboratory app and from Testing Reports in the Reports app, for the people who can read the [testing statistics](../functional/laboratory_module/features/head-of-department.md#6-testing-statistics-us-hd18).
- A person with the statistics' all-departments scope sees every department and can narrow the page to one; a person with the own-department scope sees only their departments. Tests of other departments never reach their browser.
- The customer and the customer's sample name show only to people who can read test requests; others see the lab code only.

### Period

- One period drives every figure, chart and table of the page. It opens on the current month.
- Presets: today, yesterday, this week, last week, this month, last month, this quarter, last quarter, this year and last year, with weeks starting on Monday, in the laboratory's time zone. A custom range takes a start and an end date from date pickers; a range ending before it starts cannot be applied. Apply sets the custom range, and Reset returns to the current month.
- The page names the period in words, such as "1 Nov 2026 – 30 Nov 2026".
- Each figure is compared with the previous period of the same number of days, ending the day before the period starts.

### Which date each figure counts on

Every figure counts sample tests, not samples. A sample test has several dates, so each figure names the one it counts on. Received, completed, average TAT and on time count what happened during the period; in progress and overdue count the tests open at one moment, which the card names "As of" with its date, or "As of now" while the period lasts.

| Figure      | Counts a sample test                                                                                | Date                          |
| ----------- | --------------------------------------------------------------------------------------------------- | ----------------------------- |
| Received    | whose sample was received in the period                                                             | the sample's receipt          |
| Completed   | first approved in the period, as in the statistics                                                  | the first approval            |
| In progress | that reached its department and was neither approved nor cancelled at the end of the period, or now | the end of the period, or now |
| Overdue     | in progress at that moment with its due date before it, as in the statistics                        | the end of the period, or now |
| Average TAT | completed, in days from its sample's receipt to its first approval                                  | the first approval            |
| On time     | completed by its internal due date, as a share of the completed                                     | the first approval            |

- A sample test belongs to the department of its latest testing task, or before it has one, to the department of its way of testing.
- The target TAT of a test is the time from its sample's receipt to its internal due date.
- A share or an average without completed tests stays empty and shows "–".

### Sections

- **Figures.** One card per figure of the table above, with its value, how many tests it rests on (the samples received, the completed tests a TAT or share is taken over, or the in-progress tests overdue are among), when it counts, the change from the previous period as a count and a percentage, a sparkline of the period and an icon. Hovering the change shows both periods' values; a figure without a previous value shows "No comparison" and says why. Green means the change is better and red worse: more completed, a higher on-time share, fewer overdue and a shorter TAT are better; received and in progress are neither and stay grey. Hovering the card's info icon says how the figure is counted. Clicking a card opens its details.
- **Test volume.** Tests received and completed over the period, as bars by day, week or month; the page picks days for a period of up to 31 days, weeks up to 120 days and months beyond, and the person can switch. Hovering a bar shows its values; clicking it opens the tests of that day, week or month.
- **Status.** A donut of the current status of the tests received in the period, with their total in the centre and each status's count and share. Clicking a status opens its tests.
- **Turnaround.** The period's average actual and target TAT and the number of completed tests they are taken over, the averages by day, week or month of approval, and the completed tests that took longer than their target. Clicking a point opens the tests completed then.
- **Departments.** Per department the person sees, with zeros for one without tests: received, completed, completion rate (completed among completed and in progress, with both counts on hover), average TAT, on-time share, in progress and overdue. Clicking a department opens its details.
- **Workload and backlog.** The tests in progress per department split into on time and overdue, as of the moment of the figures, the in-progress count over the period, and the total and per-person booked hours and bookings of the bookings starting in the period, other than cancelled ones. Clicking a department's bar opens its backlog.
- **Records.** Every test the period counts, under a chip naming the period, searchable by lab code, sample name or parameter, filtered by figure, status, department and a received date range within the period, sortable by each column and shown 20, 50 or 100 to a page. Status and deadline are separate columns: the deadline reads overdue, on track, met or missed. A row opens its sample test in a read-only dialog; its lab code opens the full record in a new tab. The filtered rows export to a CSV file, which Excel opens.

### Details

- Details open in a drawer over about two thirds of the page, or all of it on a narrow window, titled by what was clicked and the period, with a short breakdown of what was clicked and its tests in the same table as Records. The page behind keeps its period, department, chart settings and scroll; closing the drawer or pressing Escape returns to it as it was.
- Overdue details show for each test: lab code, sample name, customer, parameter, department, received, due, days overdue and status.
- A department's details show its figures, its volume chart and its tests.
- A figure's details break it down by department; choosing a department narrows the tests to it, and choosing it again shows them all.

### States

- On the first load, the cards and charts show grey placeholders of their shape. A later load keeps the current figures dimmed until the new ones arrive.
- Every section keeps its size whatever the period holds, so changing the period does not move the page. A section without data says so inside its chart or list.
- A failed load says so with a Retry button; the period stays as chosen.

## Related documents

- [Head of department](../functional/laboratory_module/features/head-of-department.md)
- [Lab head](../functional/laboratory_module/features/lab-head.md)
- [Report trends](../functional/shared.md#sh-15-report-trends)
- [Styling](../conventions/styling.md)
