# MediLab

MediLab is a laboratory management system on Odoo 20 Community. One installation serves one testing laboratory, in food, cosmetics, pharmaceuticals and environment. It tests samples by the method the customer agreed, such as a TCVN method, and returns the measured results in a signed test report. Comparison with a regulation such as QCVN is optional, only for the parameters the customer asked to compare. People work on the web and on Medilab Mobile, the phone app.

What a person sees and may do follows their permissions, their department and their team.

## Roles

- **Sample delivery staff** (nhân viên giao nhận mẫu): collect, receive and label samples, hand them to departments, carry dispatches to subcontractors, hand over and post reports, return samples.
- **Tester** (thử nghiệm viên, also lab QA): claims or is assigned testing tasks, books and runs tests, enters and signs results, disposes of samples.
- **Head of department** (trưởng phòng): runs one department's tasks, schedule, results and outsourcing, and handles insufficient samples. Has every feature of a tester.
- **Lab Head** (trưởng phòng thí nghiệm): maintains parameter authorizations, signs test reports, decides reschedule requests and priority reviews, reads laboratory-wide statistics, and works as head of department in every department.
- **Administrator** (quản trị viên): holds every permission; maintains master data, people, roles, approval chains, task routing, report templates and settings.
- **Subcontractor** (thầu phụ): an outside laboratory's people, who see only their own dispatches and enter results on the portal.
