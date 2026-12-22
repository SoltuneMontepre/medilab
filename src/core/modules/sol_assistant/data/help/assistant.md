# What is the assistant and what can it do?
Keywords: assistant, modes, read only, ask first, act, do it, wait, tag, @, conversation history, daily limit, ask for more, limit request, assistant log, trợ lý, trợ lý AI, chế độ, chỉ đọc, hỏi trước, thực hiện, cuộc trò chuyện với trợ lý, hạn mức trợ lý, xin thêm hạn mức
The assistant is a panel beside every screen of the application, on the web and on Medilab Mobile. Every person of the laboratory with an internal user can ask it about their work and have it act for them.

**It acts as you.** It reads and acts with your permissions, departments and teams, never more. What the system refuses you, it refuses the assistant.

**Modes.** You choose how far it goes:

- **Read only**: it reads, explains and plans, and changes nothing.
- **Ask first**: it shows each change and makes it once you confirm.
- **Act**: it makes the changes you may make without asking, also those that affect someone else.

A new conversation offers a few messages to start with, such as **What are my tasks today?**; click one to send it. An administrator keeps that list in **Laboratory › Configuration › Assistant Starters**.

In **Ask first** it asks you to confirm each change; in every mode it asks you to confirm a change to a record it did not find first or with a warning to tick, and asks when it is unclear which record or value you mean; when you named several, tick each one you mean and choose **Use these**. Choose **Do it** or **Wait** on the change shown; once it is made, the card shows the system's confirmation of it, and the screen behind the panel shows the change without reloading; if the form there has changes you haven't saved, the card offers **Reload**, which drops them. Several changes asked in one message, up to 20, even for several requests, show as one card, made in order with one **Do it**; untick a row to leave that change out, with the changes on the same record after it. Each row names the record it changes and shows whether it was made; when one fails, the others are still made, except those on the same record after it, which are not attempted. A change left waiting stays in the conversation to do later. What it reads, works out and does shows as a timeline of steps, open while it works or waits for you and closed once everything is done; click its header to open it again, and a step to see what it looked at, the values it changes or why it failed.

**It never signs.** For signing or approving, it shows the document with **Sign**, which opens its signing dialog, where you sign yourself: with a code of your signing authenticator, or with one click while your signing window is open; if you close it without signing, the card says **Not signed** and offers **Sign** again, and it shows **Signed** once you have signed, even on the document's own screen. When something stops the signature, such as a missing signature image, it says what to set up first, with **Open My Signature**. Rejecting and withdrawing stay with you on the document.

**What it cannot do.** When it cannot do something for you, it shows where you do it: what applies to the record in its status, such as rejecting a draft payment rather than deleting it, the steps on the screen and a button named for the record, such as **Open the payment**, or **Show me** when there is no record or the place is on another screen, which opens the screen and points to the place.

**Leaving a choice to it.** Say so and it chooses instead of asking, then tells you what it chose. For an order whose samples can come on the earliest day, it takes the next working day and gives the day the laboratory's schedule has the results ready. A percentage you give with a quotation, such as **quote 10%**, is the advance; say **discount** for a discount. You need not say how the customer pays: they choose when they pay.

**Files.** Add images, such as a photo of a label, for it to read, and PDF or office files for it to attach to a record; it does not read those. It shows where the files go and attaches them once you choose **Do it**. It can read the text of a file a record already holds that you may open, such as a certificate's document, when the records do not answer your question; of a very long file it reads the first part only and tells you so. A scanned file has no text for it to read.

**Context.** The record you have open is attached to your next message as a tag; you can remove it. On a list, up to 20 selected records are attached. Type `@` and a code or a name to tag a record or a person: pick it from the list with the arrow keys and Enter, or with a click. Pasting a record's address from the browser tags that record too.

**Conversations.** Your history lists your conversations newest first, to open, continue, rename or delete. Only you read them. They are removed after 90 days by default.

**Record and limits.** Every action is in the audit trail under your name, marked as taken through the assistant, and in the assistant log, where you read your own: open your history in the panel and choose **My assistant log** at its foot. An administrator sets a daily usage limit, 5,000,000 tokens a person and 100,000,000 for the laboratory by default. Past your limit the assistant says so at once and when your count starts again, at midnight. From 90 % of it, click the usage ring under the message box to see the tokens you used and when your count starts again, and to ask an administrator for more, with your reason; once you reach it, the conversation offers the same; you have one open request a day, and you are notified when it is granted or declined. Past the laboratory's limit, tell an administrator.

**Deciding requests for more.** Administrators are notified of each request, which waits in their queue as a task until one decides it, and decide it under **Laboratory > Configuration > Assistant Limit Requests**, or by asking the assistant: **Start Today's Count Again** gives the person their whole daily limit again until midnight, **Set Daily Limit** sets their own limit to a figure above what they used, and **Decline** needs a reason the person is told.

Source: docs/functional/shared.md, docs/specs/assistant.md
