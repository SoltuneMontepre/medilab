# How do I collect samples at the customer?
Keywords: collect samples, sample collection, collection trip, collection task, start collection, samples arrived, collection failed, lấy mẫu, chuyến lấy mẫu, giao nhận mẫu, đang đi lấy mẫu tại khách hàng, mẫu đã về đến đơn vị, không lấy được mẫu, nhân viên giao nhận mẫu
Sales schedules a sample collection task on a confirmed order and may optionally pick who collects the samples (**Collected By**). Leaving it empty puts the task in the shared queue of sample delivery staff; picking a staff member assigns it directly to their tasks. The task includes the appointment, the place (by default the customer's address) and a note naming whom to contact, the expected samples and any amount still due. You are notified when it arrives and reminded before it starts.

1. Claim the task from the queue (unless Sales already assigned it to you). It then shows on your schedule and to-do list. Claiming a collection closer than the travel buffer (60 minutes by default) to another of your open collections is refused.
2. Press **Start collection** when you leave for the site. The expected samples become collecting (đang đi lấy mẫu tại khách hàng) and the trip's draft handover record opens, listing every sample to collect.
3. At the site, record each sample's physical state, number of physical samples, packaging, condition (good, unusable or insufficient) with a note, and photos. A sample you do not record was not handed over.
4. Have the customer read and sign the handover record. You can record the handover before **Samples arrived**.
5. Back at the laboratory, press **Samples arrived** (mẫu đã về đến đơn vị). The samples the signed record lists in good condition are received; samples no signed record lists go back to expected for another collection. This marks the task done; nobody marks it done by hand.

Everything can be done in Medilab Mobile, and the web offers the same actions on the test request the task opens, only to the staff member who claimed it.

If you started the collection by mistake and no handover record has been signed yet, you can undo starting the collection to put the samples back to expected.

If the customer hands nothing over, record **Collection failed** (Không lấy được mẫu) with a reason. It is offered only while the trip has no signed handover record. The samples go back to expected, the draft record is deleted, the task is cancelled and the order's salesperson is notified to arrange another collection.

Source: docs/functional/laboratory_module/features/sample-delivery-staff.md
