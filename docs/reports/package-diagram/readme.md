# Package diagram

The UML package diagram of the capstone report: the modules of the repository the report covers, the Medilab Sync application, the Odoo packages they depend on and the dependencies between them.

![MediLab UML package diagram](medilab-packages.png)

## Files

- [medilab-packages.svg](medilab-packages.svg): the diagram and its source.
- [medilab-packages.png](medilab-packages.png): its picture for the report.

## Changing the diagram

Edit `medilab-packages.svg`, then write the picture with a Chromium browser:

```bash
chrome --headless=new --hide-scrollbars --window-size=2000,1340 --screenshot=medilab-packages.png medilab-packages.svg
```

## Related documents

- [Swimlane diagrams](../swimlane-diagram/readme.md)
- [Reports](../readme.md)
