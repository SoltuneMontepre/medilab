# Relationships in the system context diagram

What the lines of the [C4 system context diagram](readme.md#system-context) mean, how they differ from the flows of the [context diagram](../context-diagram/readme.md), and why no line runs from MediLab back to a person. Each statement names where c4model.com says it, with a picture of the passage, or says that it is a choice of this model.

The pictures are from [c4model.com](https://c4model.com) by Simon Brown, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), read on 12-12-2026.

## Summary

| Statement                                                                                   | Basis                                   |
| ------------------------------------------------------------------------------------------- | --------------------------------------- |
| Both diagrams draw the system in the centre with its users and the systems around it        | C4 states it                            |
| The system context diagram leaves out technologies and protocols                            | C4 states it                            |
| A line may show a dependency or a data flow                                                 | C4 states it: the choice is the author's |
| Every line has one direction and a label that matches it, more specific than "Uses"         | C4 states it                            |
| A label that says what is done reads better than one that only names the data               | C4 states it                            |
| This model's lines are dependencies, drawn from the element that starts the interaction     | Choice of this model                    |
| One line from a person to the system covers the request and its answer                      | C4's example shows it; not a stated rule |
| A line reaches a person only from a system that contacts them by itself, such as e-mail     | C4's example shows it; not a stated rule |

## The same shape as the context diagram

A system context diagram draws the system as one box in the centre, surrounded by its users and the other systems it interacts with. The DFD level 0 context diagram has that shape too: one process and the entities around it.

![System context diagram: purpose and level of detail](evidence/system-context-purpose.png)

Source: [System context diagram](https://c4model.com/diagrams/system-context), first two paragraphs.

The elements around the system are the people and the software systems directly connected to it, which matches the entities of the context diagram.

![System context diagram: supporting elements](evidence/system-context-supporting-elements.png)

Source: [System context diagram](https://c4model.com/diagrams/system-context), Supporting elements.

The second paragraph of the first picture is why the lines of the system context view carry no protocol, while those of the container and component views do: the focus is on people and systems, not on technologies and protocols.

## What a line means

C4 does not fix what a line means. It may show a dependency, such as "reads from", or a data flow, such as the name of the data; the author chooses, and the label must match the direction of the arrow.

![FAQ: should the lines represent dependencies or data flow](evidence/faq-dependencies-or-data-flow.png)

Source: [FAQ](https://c4model.com/diagrams/faq), first question.

So the difference between the two diagrams is a choice, not a rule of C4:

| Diagram                        | A line is                          | Its label                                                    | Its arrow points                                |
| ------------------------------ | ---------------------------------- | ------------------------------------------------------------ | ----------------------------------------------- |
| Context diagram (DFD level 0)  | One data flow                      | The data it carries: "Test Orders", "Invoices and Receipts"  | The way the data moves                          |
| System context diagram (C4)    | One dependency between two elements | What the source does: "Orders tests, pays and reads test reports" | From the element that starts the interaction |

A DFD has no such choice: its lines are data flows by definition. The same passage of the FAQ gives the reason this model words its labels as actions: a label that says what is done, such as "sends customer update events to", describes more than the name of the data alone.

## Direction and labels

C4's notation recommendations ask three things of every line: it has one direction, its label matches that direction and the intent of the relationship and is more specific than "Uses", and between containers it names the technology.

![Notation: relationships](evidence/notation-relationships.png)

Source: [Notation](https://c4model.com/diagrams/notation), Relationships.

One direction per line is why this model has no line with two arrow heads. Where both sides start an interaction, there are two lines: MediLab asks the Payment Gateway for payment links, and the Payment Gateway notifies MediLab of payments.

## No line from MediLab back to a person

Every person in the model starts their own interactions: they open the web application, the portal or the phone app, and MediLab answers within that interaction. With lines drawn as dependencies, one line from the person to MediLab covers both the request and the answer, so a second line back would repeat the same relationship.

No passage of c4model.com states this as a rule. Its own example of a system context diagram draws it that way: the customer has one line to the Internet Banking System, "Views account balances, and makes payments using", and the system has no line back to the customer, although it shows them their balances.

![System context diagram: the Internet Banking System example](evidence/system-context-example.png)

Source: [System context diagram](https://c4model.com/diagrams/system-context), Example.

The same example shows when a line does reach a person: the e-mail system has a line to the customer, "Sends e-mails to", because the e-mail arrives without the customer asking for it. The line starts at the e-mail system, not at the Internet Banking System, which only has a line to the e-mail system.

MediLab contacts people the same way, through the Email Service and the Push Service. The model draws MediLab's lines to both, and does not draw the lines from those two systems to the people who receive the e-mail and the pushes. That leaves the view with fewer lines; it is a choice of this model, and C4's example draws such a line.

## Related documents

- [C4 model](readme.md)
- [Context diagram](../context-diagram/readme.md)
- [Reports](../readme.md)
