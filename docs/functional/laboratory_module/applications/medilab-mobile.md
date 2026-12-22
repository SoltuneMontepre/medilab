# Medilab Mobile

Medilab Mobile is the phone app of the laboratory's staff. It brings the work done away from a desk to the phone: the to-do list and its tasks, the personal calendar, conversations, scanning sample labels and container QR codes, sample photos, the customer's signature on a handover record, carrying dispatches to subcontractors, delivering test reports to customers, entering and signing results at the bench, and signing test reports and change requests. It reaches MediLab through the Laboratory module's [REST API](../overview.md#laboratory-files) and receives pushes through [Firebase Cloud Messaging](../../shared.md#4-firebase-cloud-messaging-mobile-push). MediLab checks every call with the person's permissions, so the app shows and does only what the person may see and do on the web. [Medilab Mobile](../../../specs/medilab-mobile.md) specifies its routes, pushes and updates.

## Platforms and installation

| Rule        | Description |
| ----------- | ----------- |
| Platforms   | Android and iOS phones and tablets, built with React Native and Expo from one TypeScript code base. The first release is for Android. |
| Installing  | Staff install the Android app from an APK the laboratory publishes in its release bucket. Each release also builds an app bundle that the release owner uploads to a Google Play testing track. A tester who installed the app from Google Play takes each new version from the track, which the release owner updates with every release. Android installs the APK over that app only when Google Play signs the app with the upload key; otherwise a phone that MediLab offers a newer APK than the track has stays on the updating screen until the track has that version, or the tester uninstalls the app and installs the APK. |
| Languages   | Vietnamese by default, or English, chosen at sign-in or in the Account tab, and kept for the next start. |
| Connection  | The app works online. An action that cannot reach MediLab is not done: the app says so and offers to retry. A photo or a signature not sent yet stays on the phone until it is sent or the person discards it. |
| Modules     | A screen whose module is not installed is not shown, such as container scanning without Inventory or support requests without E-commerce ([SH-01](../../shared.md#sh-01-modular-installation-and-integration)). |

## Navigation

The app looks and moves like the web, following [UX and UI](../../../conventions/ux-ui.md#medilab-mobile) and [Styling](../../../conventions/styling.md#medilab-mobile).

| Rule          | Description |
| ------------- | ----------- |
| Tabs          | The bottom of the app has the tabs Tasks, Scan, Conversations and Account. Scan shows only to a person who scans sample labels, and Conversations counts the unread messages. |
| Navbar        | Every screen has the web's navbar: the screen's title, its actions and the notifications, marked while one is unread. A screen opened from another has a way back. |
| Apps          | The Tasks tab starts with a row of the other apps the person may use, as the web's app drawer lists them: the personal calendar, the results waiting for their signature, the test reports waiting for their signature, the change requests waiting for their approval, the handover records and the support requests. Each app but the calendar counts the documents waiting there for the person: the results, reports and change requests they are to sign, the draft handover records whose samples they took and that wait for the customer's signature, and the open support requests they took or nobody took. More than four apps scroll sideways. |
| Account       | The Account tab shows the person's name and department, their signature, which they draw or pick from the phone, the server, the notification settings, the language and signing out. |
| Records       | A record opened from a tab, a notification or a push opens over the tab and returns to it. A push that starts the app opens its record over the Tasks tab. Test requests and test reports open read-only in the app; orders, invoices and payments open on the web. |
| Lists         | A list is read again when pulled down and reads its next page when scrolled to the end. |

## Updates

| Rule        | Description |
| ----------- | ----------- |
| Checking    | The app asks MediLab whether it has an update when it starts and whenever the person comes back to it after at least a minute away. A permission dialog, the camera or a picker the app opens is part of the task and asks nothing. |
| Mandatory   | When MediLab has an update, the app shows an updating screen and cannot be used until the update is installed. The person cannot postpone it. |
| Code only   | An update that changes only the app's code downloads, and the app restarts into it. |
| New install | An update that needs a new install downloads the APK and opens Android's installer. |
| Signed      | The app installs only updates signed with the laboratory's key. An unsigned or altered update is refused, and the app keeps the version it has. |
| Releases    | An administrator stops a release in MediLab, so no phone downloads it any more, and sets the oldest version MediLab still serves. Rolling back publishes the previous release again, signed by the release pipeline. A phone with an older version than the oldest served shows only the updating screen. |

## Signing in

| Rule        | Description |
| ----------- | ----------- |
| Server      | The MediLab address is built into the app. A release build signs in only there, over HTTPS, and the sign-in screen asks for nothing but the login and password. A development build, or one made for a MediLab served over HTTP, shows the address and lets the person change it. |
| Login       | The person signs in with their MediLab login and password. The phone gets its own device key, kept in the phone's secure storage; the password is never stored. |
| Who         | Only people with an internal user sign in. A customer, a subcontractor or a portal user is refused. |
| Device      | The phone is a device of the REST API, like a computer running [Medilab Sync](medilab-sync.md): an administrator sees it with the person's other devices and revokes it. A revoked device or an archived user is refused at the next call; the app removes the key and returns to sign-in. |
| Pushes      | Signing in registers the phone's Firebase token for the person; signing out turns the token off and removes the device key from the phone. |

## Tasks and notifications (SH-10, SH-11, US-HD17)

| Rule          | Description |
| ------------- | ----------- |
| Home          | The app opens on the Tasks tab: the person's apps, then their day ([SH-10](../../shared.md#sh-10-tasks-and-to-do-list)): today's planned tasks, the next tasks to do, the tasks waiting in the queues they can claim from, and their finished work. A task planned today shows once, on today's plan, and the next tasks leave it out. Each task shows the next action its own screen offers, taken from the day, so the Tasks tab never offers an action the task refuses, such as marking a collection done. Each part opens its list, and today's plan opens the calendar. |
| To-do list    | The person's open tasks and the tasks waiting in their queues, newest first, and their finished tasks, latest done first. Opening a task opens its document at the action to take: a department's receipt task opens the sample handed over, where the department records its receipt. |
| Lifecycle     | The person claims a task from a queue, starts it and marks a task created by hand done, as on the web. A task already claimed by someone else cannot be claimed. |
| Managing      | A person with the task permissions, such as a head of department for their department, assigns a waiting task, reassigns one with a reason and creates a task by hand with an assignee and a deadline. |
| Notifications | The person's notifications ([SH-11](../../shared.md#sh-11-schedules-and-reminders)), unread first; opening one opens its document and marks it read. |
| Pushes        | A push names the event and the document's code. Tapping it opens the document; when the person can no longer see the document, the app says so instead of showing an empty screen. A push to a tester never names the customer or the customer's name for a sample. |
| Preferences   | The person turns pushes on or off per event in the notification settings of the Account tab, which are their notification preferences ([SH-11](../../shared.md#sh-11-schedules-and-reminders)). Mandatory events cannot be turned off. |

## Conversations (SH-12, US-S23)

Conversations follow [SH-12](../../shared.md#sh-12-conversations).

| Rule             | Description |
| ---------------- | ----------- |
| Conversations    | The person's direct and group conversations, the same as in Discuss on the web, with their unread messages. New messages appear without reloading while the app is open. |
| Messages         | Text, photos from the camera or the gallery, and files. A message can mention a person with @. |
| Chatter          | A task or test request opened in the app shows its chatter, and the person posts a note on it. The app never sends a chatter message to a customer. |
| Mute             | The person mutes a conversation, so its messages are no longer pushed to them. |
| Support requests | With E-commerce installed, sales see the support requests they handle, take a waiting one and answer it, following [Support](../../ecommerce_module/features/sales.md#7-support-us-s20-us-s23). The customer reads the answer on the portal and is notified as on the web. |

## Scanning (US-HD06, US-T30, US-T31)

| Rule          | Description |
| ------------- | ----------- |
| Camera        | The app reads QR codes with the phone's camera. The code can be typed when a label cannot be read. |
| Sample label  | Scanning a sample's label opens the sample by its lab code, and scanning a portion's label opens its sample by the portion code, with the portion's department and tests; either shows only what the person may see of the sample. From it, a person of a department the sample was handed over to records its receipt ([US-HD06](../features/head-of-department.md#2-samples-and-results-us-hd06-to-us-hd09)), and a tester claims the unassigned testing tasks of their department on it. A head of department whose department tests an insufficient sample on hold asks for it to be collected again from it, as on the web ([US-HD07](../features/head-of-department.md#2-samples-and-results-us-hd06-to-us-hd09)). A person outside the department is refused, as on the web, and so is the label of another department's portion: the sample it opens says whose portion it is and offers no receipt. |
| Container     | With Inventory installed, scanning a container's QR code opens it. A tester opens a sealed bottle, adds the bottles they use to a preparation, or adds the containers a test used to the result they are entering, following [Containers and use](../../inventory_module/features/tester.md#1-containers-and-use-us-t12-to-us-t16). |
| Labels        | The label of an opened bottle or a prepared solution opens as a PDF that the person prints or shares from the phone. |

## Testing at the bench (US-T30, US-HD17)

| Rule          | Description |
| ------------- | ----------- |
| Test          | A testing task shows its sample's lab code, its parameter, its way of testing and its due date, its method's steps, each with how long it takes, what to do, its note and where it is done, or that the method has none, and the [standards panel](../features/tester.md#8-standards-of-a-test-us-t37-us-t38) with its warnings. A test locked outside accreditation shows the lock and takes no result. |
| Result        | The tester enters the result as on the web: for a quantitative way, the number in the unit the way of testing has on the sample's type, with its kind, measured value, below LOQ or not detected, which typing the number preselects from the LOD and LOQ and the tester may change, while the phone shows the text MediLab will print for it; for a descriptive way, a description; and its conclusion, following [Results](../features/tester.md#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22). A result that is unusual or close to the regulation limit shows the same warning as on the web before it is sent. The tester types the value: the phone links no file, so a result is sent from it without raw data, also when its machine requires raw data on the web. |
| Sending       | The tester sends the result for approval and signs it with a deliberate action and a confirmation, as on the web ([SH-04](../../shared.md#sh-04-signatures-and-digital-signing)). |
| Approving     | A head of department sees the results of their department waiting for their signature, and signs or rejects one with a reason, following [Samples and results](../features/head-of-department.md#2-samples-and-results-us-hd06-to-us-hd09). |
| Read only     | A result that is approved, or waiting for someone else's signature, is shown and cannot be changed. |

## Collecting and receiving samples (US-SD04, US-SD05, US-SD16 to US-SD19)

A collection at the customer's site is done on the phone from start to arrival; only printing the labels needs a computer.

| Rule             | Description |
| ---------------- | ----------- |
| Collection tasks | Sample delivery staff see their collection tasks with their time and place, following [Collecting samples](../features/sample-delivery-staff.md#1-collecting-samples-us-sd01-to-us-sd05-us-sd16-to-us-sd18). |
| Start collection | **Start collection** on a claimed task, pressed when leaving for the site, sets the request's expected samples to collecting. |
| At the site      | For each sample of the task's request, staff see the samples expected with the container and amount each needs, and enter its physical state, the number of physical samples handed over, their packaging chosen from a dropdown of packaging types, such as bottle, jar or bag, and its condition (good, unusable or insufficient) with a note. They type no amount or unit. These fill the draft handover record with the same fields the web's record has. |
| Photos           | Photos taken with the camera when a sample is collected or received are attached to the sample. After each shot the person sees the photo and sends it or takes it again. Testers never see them. |
| Handover record  | Sample delivery staff open the draft handover record of the request and give the phone to the customer. The app shows the record as the PDF that will be issued, in the customer's language, with what was just entered; **Sign** is enabled once the customer has scrolled to its end. The customer signs by hand on the screen and confirms. The staff member's own stored signature is added for their side. The signatures, the time and the phone are recorded, and the signed PDF, the one that was shown, is emailed to the customer. A signed record is only shown. |
| Samples arrived  | **Samples arrived** on the task, pressed back at the laboratory, receives the samples the signed record lists in good condition; staff may enter where they are stored. It ends the trip: the task is done, and the samples no signed record lists go back to expected. It is refused while the record is unsigned. |
| Ending the trip  | A collection task offers no **Mark done**, on the task or in the Tasks tab. When the customer hands nothing over, staff press **Collection failed** and give a reason, while the trip has no signed record: the samples go back to expected, the draft record is deleted, the task is cancelled and the order's salesperson is notified. |
| The record       | The task opens its trip's handover record while it is a draft and once it is signed, so staff always reach the signed record from the task. |
| Correcting       | While the trip's samples have not arrived, the staff member who took them corrects a signed record of the trip with **Correct**: a new draft record lists the same samples with what the signed one holds, staff change what was wrong, and the customer reads and signs it as the first. Once signed it replaces the corrected record for its samples; the corrected record is kept and only shown. A correction the customer has not signed when the samples arrive is deleted. |
| Handover to departments | Staff scan the labels of received samples and of their portions; each scanned label says "Added <code>." and joins, right under the camera, the group of every department its sample can still go to: a portion only its own department's, a sample's label each department that tests it and does not have it yet. Each group has its own button, "Hand over N to <department>", so a sample only one department tests needs no choice. After a handover, a sample's label stays listed under the other departments it can still go to, and one with no department left says so. Handing a portion over to another department is refused. Each sample's handover to that department is delivering until a person of the department scans the label to record the receipt ([Scanning](#scanning-us-hd06-us-t30-us-t31)). A sample without a printed label, or a department that tests none of its parameters, is refused. |

## Carrying dispatches and delivering reports (US-SD13, US-SD14, US-SD20)

Sample delivery staff hand over the dispatches they carry and record the reports they deliver from the phone, and Sales start a report's delivery there, with the web's checks and refusals. A button shows only when the person may take its action, from the same rules as the web's form.

| Rule              | Description |
| ----------------- | ----------- |
| Dispatch          | The carry task of a dispatch opens the dispatch: its code and status, the subcontractor with its address, contact person and phone, the samples by lab code with their tests, the sample delivery staff taking it, the delivery service and tracking number, the date sent, the date the results are expected back and the failure reason, following [Carrying outsourced samples](../features/sample-delivery-staff.md#3-carrying-outsourced-samples-us-sd13). It lists only the sample tests the person may read. A head of department sees the dispatch without **Hand Over**; sample delivery staff who do not carry it do not see it. |
| Hand Over         | The dispatch's own sample delivery staff press **Hand Over** on the draft, once nothing but its carrier stops it being sent, and enter the delivery service and its tracking number when a courier takes it; a delivery service without a tracking number is refused. The dispatch is sent with today's date, the subcontractor is told and the carry task is done. A draft that cannot be sent yet says why, such as no date expected back. |
| Delivery failed   | Its sample delivery staff, or a person who edits dispatches, press **Delivery Failed** on the sent dispatch and give the reason, which cannot be blank. The dispatch is cancelled with the reason and its sample tests stay outsourced, as on the web. |
| Report delivery   | Sales' task to start a report's delivery and the posting task of sample delivery staff open the report's delivery: the customer, the report number, where its delivery stands, the method, the recipient with their phone and address, the postal address or the pickup appointment, who started it and when, who claimed the posting task, and once sent, when, by whom and who received it. |
| Start Delivery    | On an issued report, whoever may start its delivery, Sales with E-commerce, presses **Start Delivery** with the web's choices: in person with an optional pickup appointment, by post to an address, or by email to the customer or one of its contacts. The form starts from the test request's method, recipient and address, as on the web. By email MediLab emails the PDF at once and the report shows as sent; by post or in person the delivery waits for sample delivery staff as on the web. A report held for payment says why its delivery cannot start. |
| Record Delivery   | Staff who may deliver reports press **Record Delivery** on a delivery in person, or on a postal one whose posting task they claimed, with who received the report, the recipient's name by default, and when, now by default. The report and its test request show as sent to the customer. |
| Revoke Delivery   | The person who recorded a delivery by mistake revokes it, until a change request is raised on the report; the report waits for its delivery again, as on the web. An emailed report is not revoked. |

## Signing reports and change requests (US-LH01, US-LH02, US-LH03)

| Rule            | Description |
| --------------- | ----------- |
| Reports         | The Lab Head sees the test reports waiting for their signature from the apps of the Tasks tab, reads each report's printed results and views its PDF, following [Test reports](../features/lab-head.md#1-test-reports-us-lh01-to-us-lh03). |
| Signing         | Signing a report takes a deliberate action and issues the report as on the web ([SH-04](../../shared.md#sh-04-signatures-and-digital-signing)): with digital signing on it asks for no authenticator code and goes to VNPT SmartCA, and asks for one only when VNPT SmartCA fails, which issues the report without a digital signature. |
| VNPT SmartCA    | When the signing must be confirmed in the VNPT SmartCA app, the phone opens that app on the signing, where the Lab Head confirms with their PIN or Face ID, then switches back. The report shows **Confirm in VNPT SmartCA**, with **Open SmartCA** until the signing expires and **Check again**. Coming back to the app, and **Check again**, ask MediLab to check the signing, and the report shows it issued, still waiting, refused or expired, with MediLab's message; refused and expired leave the report pending digital signing. A phone without VNPT SmartCA says so and opens its store page, and the report keeps waiting. |
| Rejecting       | Rejecting a report requires a reason and choosing the printed results to check again, which return to their department's approval as on the web. |
| Change requests | A person on a change request's approval chain sees the change requests waiting for their approval from the apps of the Tasks tab, reads what is to change and why, and approves one with a confirmation or rejects it with a reason ([Reports and change requests](../overview.md#reports-and-change-requests)). |
| Read only       | Anyone who may read a test request sees its code, status, expected report date, samples, tests and reports, and only people who read every test request see the customer and the customer's name for a sample. Anyone who may read a test report views its PDF; an issued report or a decided change request is only shown. |

## Assistant (SH-16)

Shown only while the Assistant module is installed.

| Rule          | Description |
| ------------- | ----------- |
| Conversations | A person opens the assistant from the app's menu, starts a conversation or continues one from their history, and chooses its mode. The conversations are the same as on the web ([SH-16](../../shared.md#sh-16-assistant)). |
| Changes       | A change to confirm is shown with what it changes and **Do it** or **Wait**. A change to a schedule lists each booking's slot before and after. |
| Signing       | For a step that is a signature, the assistant opens the app's signing screen of the document, where the person signs with their confirmation. A document the app has no signing screen for is signed on the web, and the assistant says so. |
| Documents     | A record the assistant names opens in the app when the app shows it, and is otherwise named by its code. The assistant opened from a document's screen attaches that document to the next message, and typing `@` tags a record the person may read. |

## Calendar (SH-11)

| Rule    | Description |
| ------- | ----------- |
| Events  | Every person sees a read-only calendar by day or by week of the active events they attend, the same events they receive reminders for ([SH-11](../../shared.md#sh-11-schedules-and-reminders)): planned tasks, machine bookings, room bookings and other events. |
| Opening | Tapping an event opens its task or related document in the app when there is one. |

## Acceptance criteria

- Signing in stores a device key in the phone's secure storage and never the password.
- A customer, a subcontractor or a portal user cannot sign in.
- A revoked device is signed out at its next call.
- Signing out turns the phone's push token off.
- The to-do list shows the same open tasks as on the web, newest first.
- Two people claiming the same task from their phones: the second is told it is already claimed.
- Tapping a push opens its document; a document the person can no longer see shows a message instead.
- A push to a tester never names the customer or the customer's name for a sample.
- A push turned off for an event in the notification settings is no longer sent to the person.
- A message sent from the phone appears in Discuss on the web, and a message sent on the web appears on the phone.
- A note posted on a test request from the phone appears in its chatter on the web and sends nothing to the customer.
- A muted conversation's messages are not pushed to the person.
- An answer to a support request from the phone sets the request to answered and notifies the customer.
- Scanning the label of a sample not handed over to the person's department records no receipt and says why.
- Scanning a sample's label lets a tester claim only the unassigned testing tasks of their own department.
- A result entered and signed on the phone shows on the web waiting for the head of department, with the tester's signature.
- A head of department may approve their own result on the phone, as on the web; the Lab Head reviews it when signing the final report.
- A photo taken on the phone appears on the sample on the web and not to testers.
- A handover record signed on the phone records the phone and emails the PDF; it cannot be changed afterwards.
- Starting a collection on the phone shows its samples as collecting on the web; confirming the arrival shows them as received, with the sample counts, packaging and conditions entered at the site.
- The customer cannot sign a handover record on the phone before its PDF has been shown to its end.
- Confirming the arrival of a collection whose handover record is unsigned is refused with a message.
- Neither a collection task nor its card in the Tasks tab offers **Mark done**; confirming the arrival marks it done and puts the samples no signed record lists back to expected.
- **Collection failed** without a reason is refused; with one, before the record is signed, the samples show as expected on the web and the order's salesperson is notified. After the record is signed, it is not offered.
- A collection task whose record is signed still opens the record, read-only.
- At the site, the app asks for the number of physical samples and a packaging type from the dropdown, shows the expected container and amount, and has no field for an amount or a unit.
- Correcting a signed record of a trip not yet arrived creates a new draft with the same samples and values; once the customer signs it, the arrival receives what the correction holds, and the corrected record is unchanged.
- A head of department scanning the label of an insufficient sample on hold of their department asks for it to be collected again, which schedules a collection task as on the web.
- Scanning two labelled, received samples and handing them over to a department creates one delivering handover for each; a sample whose label was not printed is refused.
- Scanning a portion lists it only under its own department; scanning the label of a sample two departments test lists it under both, and after handing it to one it stays under the other.
- Handing a portion over to another department is refused and hands nothing over.
- Scanning another department's portion opens its sample with the portion and its department and offers no receipt; scanning the department's own portion records the receipt.
- Claiming a task or asking for a collection again on a sample opened by a portion's label keeps showing that portion; once the department has received the sample, another department's portion only says whose it is.
- The carry task of a dispatch opens the dispatch; its sample delivery staff hand it over and it shows as sent on the web, with the date and the carrier; handing it to a delivery service without a tracking number is refused.
- **Delivery Failed** without a reason is refused; with one, the dispatch is cancelled with the reason and its tests stay outsourced.
- A head of department sees a dispatch without **Hand Over**, and sample delivery staff who do not carry it do not see it.
- A report's posting task opens its delivery; the staff member who claimed it records the delivery and the report shows as sent to the customer; revoking it puts the report back to waiting for delivery.
- Sales start the delivery of an issued report from the phone: by email the customer receives the PDF and the report shows as sent; by post a posting task waits for sample delivery staff.
- A person without the permission to deliver reports sees no **Record Delivery**, and recording as them is refused.
- The Lab Head views a draft report's PDF and signs the report from the phone with a confirmation; the report shows as issued on the web.
- Signing a report that must be confirmed in the VNPT SmartCA app opens VNPT SmartCA on the signing; confirming there and coming back shows the report issued, and a phone without VNPT SmartCA opens its store page while the report keeps waiting.
- With digital signing on, the Lab Head signs a report on the phone without an authenticator code; when VNPT SmartCA cannot be reached, the app asks for their code and the report shows as issued without a digital signature.
- Rejecting a report on the phone requires a reason and at least one printed result to check again, and sends the chosen results back to their department.
- Approving or rejecting a change request on the phone applies or refuses it as on the web, and rejecting without a reason is refused.
- Opening a test request on the phone shows its samples, tests and reports read-only, and hides the customer and the customer's sample names from testers; orders, invoices and payments open on the web.
- The calendar shows by day and by week only the active events the person attends, and tapping one opens its task or related document.
- An action without a connection is refused with a message and changes nothing; an unsent photo stays on the phone.
- Container scanning is not shown when Inventory is not installed, and support requests are not shown when E-commerce is not installed.
- A phone with an update waiting cannot be used until it has installed it.
- An update not signed with the laboratory's key is refused, and the app keeps the version it has.
- A phone with a version older than the oldest one MediLab serves shows only the updating screen.
- After a release is rolled back, phones return to the previous version at their next check.

## Related documents

- [Laboratory overview](../overview.md)
- [Shared technical features](../../shared.md)
- [Tester](../features/tester.md)
- [Head of department](../features/head-of-department.md)
- [Lab head](../features/lab-head.md)
- [Sample delivery staff](../features/sample-delivery-staff.md)
- [Inventory tester](../../inventory_module/features/tester.md)
- [Sales](../../ecommerce_module/features/sales.md)
- [Medilab Sync](medilab-sync.md)
- [Medilab Mobile spec](../../../specs/medilab-mobile.md)
