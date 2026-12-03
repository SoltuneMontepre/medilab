# Database diagrams

The physical ERDs of Section IV.2 Database Design in the capstone report, in crow's foot notation. They are drawn from the Prisma files in [infrastructure/database](../../infrastructure/database) of the Laboratory, E-commerce and Onboarding modules, split into figures of 7 to 16 tables, so each is readable on one page.

## Reading a diagram

- A box is a table: its name, then its primary key, then its foreign keys and unique columns. Other columns are left out; Section 2.5 Table Descriptions of the report lists them.
- `PK` marks a primary key column, which is underlined, `FK` a foreign key and `UK` a unique column.
- A line joins the table a foreign key points to with the table that holds it. Its name is written next to it when two tables are joined more than once or a table points to itself.
- The marks at each end say how many rows take part:

  | Mark                   | Meaning      | Where                                                                                                      |
  | ---------------------- | ------------ | ---------------------------------------------------------------------------------------------------------- |
  | two bars               | exactly one  | the referenced table, when the foreign key is required                                                     |
  | bar and circle         | zero or one  | the referenced table, when the foreign key may be empty; the holding table, when the foreign key is unique |
  | crow's foot and circle | zero or many | the holding table, otherwise                                                                               |

- `→ table` after a foreign key names a table drawn in another figure.

Every table of the three modules is in exactly one figure. The tables of the inventory module are not drawn, as Section 2.5 does not describe them.

## Files

- [final](final): the picture of each diagram, named with its figure number in the report.
- [build.mjs](build.mjs): the figures with their tables, and the script that lays them out and writes the pictures.
- [schema.mjs](schema.mjs): reads the tables, keys and foreign keys from the Prisma files. Run on its own, it lists each table with its counts of columns, keys and foreign keys.

## Changing a diagram

Change the Prisma files, or a figure's tables in `FIGURES` of `build.mjs`, then write the pictures from this folder:

```bash
node build.mjs
```

Give a figure number, such as `node build.mjs 4.2.1c`, to write only that picture. The build stops when a table is in two figures, in none, or no longer in the Prisma files.

It lays out each figure with the ELK layout library, top to bottom, tries several placements and row widths, and keeps the one that prints largest on a report page. It needs Node.js, npm, which fetches the ELK layout library on the first run, and Chrome or Edge, whose path `BROWSER` can give.

## Section 2.1 Laboratory core and testing operations

### Figure 4.2.1a Test catalog, parameters, sample types, units and methods

![Figure 4.2.1a Test catalog, parameters, sample types, units and methods](<final/Figure 4.2.1a Test catalog, parameters, sample types, units and methods.png>)

### Figure 4.2.1b Regulations, accreditation, equipment and locations

![Figure 4.2.1b Regulations, accreditation, equipment and locations](<final/Figure 4.2.1b Regulations, accreditation, equipment and locations.png>)

### Figure 4.2.1c Test requests, samples and chain of custody

![Figure 4.2.1c Test requests, samples and chain of custody](<final/Figure 4.2.1c Test requests, samples and chain of custody.png>)

### Figure 4.2.1d Testing tasks, machine scheduling and outsourcing

![Figure 4.2.1d Testing tasks, machine scheduling and outsourcing](<final/Figure 4.2.1d Testing tasks, machine scheduling and outsourcing.png>)

### Figure 4.2.1e Results, test reports, change requests and signing

![Figure 4.2.1e Results, test reports, change requests and signing](<final/Figure 4.2.1e Results, test reports, change requests and signing.png>)

## Section 2.2 Laboratory platform, RBAC and file sync

### Figure 4.2.2a Users, roles and permissions, audit trail and document locks

![Figure 4.2.2a Users, roles and permissions, audit trail and document locks](<final/Figure 4.2.2a Users, roles and permissions, audit trail and document locks.png>)

### Figure 4.2.2b Notifications, push delivery and scheduled jobs

![Figure 4.2.2b Notifications, push delivery and scheduled jobs](<final/Figure 4.2.2b Notifications, push delivery and scheduled jobs.png>)

### Figure 4.2.2c Laboratory file synchronization

![Figure 4.2.2c Laboratory file synchronization](<final/Figure 4.2.2c Laboratory file synchronization.png>)

## Section 2.3 E-commerce, invoicing and payments

### Figure 4.2.3a Orders, quotations, invoicing and payments

![Figure 4.2.3a Orders, quotations, invoicing and payments](<final/Figure 4.2.3a Orders, quotations, invoicing and payments.png>)

### Figure 4.2.3b Catalog, pricing, taxes and customer support

![Figure 4.2.3b Catalog, pricing, taxes and customer support](<final/Figure 4.2.3b Catalog, pricing, taxes and customer support.png>)

## Section 2.4 Onboarding crawler and staged records

### Figure 4.2.4 Onboarding crawler and staged records

![Figure 4.2.4 Onboarding crawler and staged records](<final/Figure 4.2.4 Onboarding crawler and staged records.png>)

## Related documents

- [Reports](../readme.md)
- [Prisma files](../../infrastructure/database)
- [Conceptual ERD](../erd-diagram/readme.md)
- [Class diagrams](../class-diagram/readme.md)
