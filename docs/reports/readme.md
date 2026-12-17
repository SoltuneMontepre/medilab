# Reports

Documents, diagrams and supporting material that belong to no other folder.

- [Capstone proposal](proposal/FA26SE294_DESIGN_AND_DEVELOPMENT_OF_A_LABORATORY_I_hoangnt2.docx): the registration of capstone project FA26SE294, which binds the project's scope
- [VILAS accreditation scopes](vilas/readme.md): the accredited tests of four VILAS laboratories from the BoA organisation search, as CSV, which ground the Laboratory catalog
- [Context diagram](context-diagram/readme.md): the DFD level 0 diagram of the subsystem, with its 13 entities, 70 flows and the deviations from the capstone proposal
- [Use case diagram](use-case-diagram/readme.md): the use cases of the Laboratory and E-commerce modules traced to their user stories, with the deviations from the proposal and the script that draws the diagram
- [Conceptual ERD](erd-diagram/readme.md): the business concepts of the Laboratory and E-commerce modules in crow's foot notation, as an overview and one diagram per area, with the findings on the conceptual model, the deviations from the proposal and the script that draws the diagrams
- [Database diagram](database-diagram/readme.md): the physical ERD of the capstone report's database design in crow's foot notation, one page with the key columns of each table and a line per foreign key, drawn from its table of keys by its script
- [Activity diagrams](activity-diagram/readme.md): the system activity map and an activity diagram per business flow, with the script that builds their website, PDF and zip
- [Activity diagram website](https://soltunemontepre.github.io/medilab/): the system activity map with a page per flow, built by `activity-diagram/site/build.py` and published with GitHub Pages
- [Swimlane diagrams](swimlane-diagram/readme.md): the swimlane diagrams of the capstone report's detailed design, with a lane for each person and system and the steps each of them takes
- [BPMN diagrams](bpmn-diagram/readme.md): the business processes of service testing as BPMN 2.0 diagrams in Vietnamese, an overview and eight processes, compared step by step with MediLab in Annex 02 of the requirement confirmation, which the company signs
- [Class diagrams](class-diagram/readme.md): the class diagrams of the capstone report's detailed design, with the models, fields and actions of each design area
- [State diagrams](state-diagram/readme.md): the state diagrams of the capstone report's detailed design, with the statuses the system stores and the events that change them
- [Package diagram](package-diagram/readme.md): the UML package diagram of the capstone report, with the modules it covers and the Odoo packages they depend on
- [Payment model choices](payment-model/payment-options.drawio): the three ways of recording an advance and the chosen one, what a payment waiting for the accountant blocks, and the states of a customer allowed to pay later, with a picture of each page
- [Review 2 commitment (BM04)](BM04_hoang/SWP490_GFA26SE153_R2_Commitment_v1.1.pdf): the features, workflows, demo scenarios and tests the team commits to for Defense 1.1, as version 1.1, version 1.0 and their comparison, with the workflow guideline it follows
- [Feature list](feature-list/readme.md): the features F-01 to F-58 with the flow that owns each, their acceptance criteria and test case IDs, the 25 mandatory ones as BM04 commits them, and the script that writes the workbook submitted with BM04 and its comparison with version 1.0

- [CloudBeaver initialization evidence](cloudbeaver-initialization.md): upstream lifecycle, comparison with the older implementation, regression coverage and production verification limits
- [CloudBeaver review](cloudbeaver-review.md): strict findings, real Kubernetes verification, production evidence gaps and rollout decision
- [CloudBeaver security and peer review](cloudbeaver-security-review.md): manual review findings, MD5 protocol/storage assessment and recovery safety boundaries
- [Local setup security review](local-setup-security-review.md): the local trust boundary, private-state integrity fixes and security-owner gates
- [Sonar dispositions](sonar-dispositions.md): each SonarQube false positive the repository ignores, with its scope and the controls that make it safe
- [Bedrock models](bedrock-models.md): the models and inference profiles of Amazon Bedrock that the assistant's key reaches from Singapore, which of them were called and how to read the lists again
- [Cypress Tap and AI Skills](cypress-tap.md): verified capabilities, source pin, installation and validation requirements for local Cypress agent workflows
- [Scheduler test plan](scheduler-test-plan.md): the suspected defects of the department plan scheduler, ranked for reproduction, those reproduced and fixed, and the scheduling rules no test covers yet
- [WF-03 test plan](wf-03-test-plan.md): testing assignment and scheduling: business rules, the scenario matrix and its coverage, concurrency design, confirmed defects and open decisions
- [Main flow demo](demo/main-flow-demo.md): the script, in Vietnamese, of one order shown from quotation to the QR code on its report, with sample delivery done on the phone, the forms it shows and the screenshots to capture
- [WF-04 demo](wf-04-demo/readme.md): the script of demo scenarios DS-04a to DS-04g with the result files the tester saves, the edge cases to show and the script that seeds their samples

## Related documents

- [Documentation index](../readme.md)
