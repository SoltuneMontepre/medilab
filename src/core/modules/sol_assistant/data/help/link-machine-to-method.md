# How do I link a machine to a method?
Keywords: link machine to method, machine method, booking duration, capacity, needs a machine, no machine, shared run, measured together, liên kết máy, máy, phương pháp thử, thời lượng, sức chứa
Linking a machine to a testing method says the machine can run that method. A way of testing needs a machine when its method is linked to at least one machine; a method linked to no machine needs none.

1. Open the machine and add the testing method it can run. A machine is linked to a method only once.
2. Give the booking duration on that machine, at least one minute: preparation, measurement and the time to repeat a failed measurement, set from experience.
3. Give its capacity in samples, 1 by default.

Bookings whose ways use the same method share the machine only for exactly the same interval, up to its capacity, and several parameters of one sample measured together take one place. An ICP-MS linked to a metals method with capacity 20 measures Pb, Cd and As on 20 samples at once.

The machine must be in use, with a valid calibration and no overdue maintenance, to be booked.

**Without a machine.** A way that needs no machine has its own duration and capacity, 1 by default. Its duration follows the total minutes of its method's steps when they change, and can be adjusted. Its bookings still reserve the tester and the rooms its steps name.

Adding or changing a link recalculates at once the plans of the departments that use the method and the answers of open orders.

Source: docs/functional/laboratory_module/features/admin.md, docs/specs/scheduling.md
