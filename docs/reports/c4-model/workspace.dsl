workspace "MediLab" "C4 model of MediLab: system context, containers and the components of the Odoo server." {

    !identifiers hierarchical

    model {
        customer = person "Customer" "Orders tests, answers quotations, pays and reads the issued test reports."
        sales = person "Sales" "Keeps customers, writes quotations and confirms orders."
        headOfSales = person "Head of Sales" "Approves quotations, credit and cancellations."
        accountant = person "Accountant" "Posts invoices, confirms payments and reconciles each day."
        sampleDeliveryStaff = person "Sample Delivery Staff" "Collects and receives samples, delivers reports and returns samples."
        tester = person "Tester" "Claims testing tasks, enters results and keeps laboratory files."
        headOfDepartment = person "Head of Department" "Assigns tasks, approves results and dispatches to subcontractors."
        labHead = person "Lab Head" "Authorizes parameters and signs test reports."
        administrator = person "Administrator" "Keeps master data, people, roles, settings and devices."
        subcontractor = person "Subcontractor" "Receives dispatches and uploads results." {
            tags "External Person"
        }

        paymentGateway = softwareSystem "Payment Gateway" "Creates payment links and notifies of online payments. Provider: PayOS." {
            tags "External"
        }
        emailService = softwareSystem "Email Service" "Relays outgoing e-mail and reports its delivery. Provider: Brevo." {
            tags "External"
        }
        signatureProvider = softwareSystem "Digital Signature Provider" "Signs PDFs with the laboratory's certificate. Provider: Viettel Sign." {
            tags "External"
        }
        pushService = softwareSystem "Push Service" "Delivers pushes to phones. Provider: Firebase Cloud Messaging." {
            tags "External"
        }
        languageModel = softwareSystem "Language Model" "Understands messages and words answers for the assistant. Provider: Claude on Amazon Bedrock." {
            tags "External"
        }
        trustedSources = softwareSystem "Trusted Sources" "Public registries, such as the organisation search of the Bureau of Accreditation." {
            tags "External"
        }

        medilab = softwareSystem "MediLab" "Laboratory management system: sales, sample collection, testing, signed test reports and laboratory files." {

            web = container "Web Application" "The back office of the staff and the portal of customers and subcontractors." "Odoo 20 web client, JavaScript, OWL" {
                tags "Browser"
            }

            sync = container "Medilab Sync" "Keeps folders on the laboratory's computers in step with the laboratory files." "Tauri 2, Rust, React" {
                tags "Desktop"
            }

            mobile = container "Medilab Mobile" "Tasks, scanning, sample photos, handover signatures, results and signing on the phone." "React Native, Expo, TypeScript" {
                tags "Mobile"
            }

            odoo = container "Odoo Server" "Business logic, the REST API under /medilab/api/v1, webhooks and scheduled jobs." "Odoo 20 Community, Python" {

                laboratory = component "Laboratory" "Master data, sample collection, testing, signing, test reports, laboratory files, tasks, notifications, permissions, audit trail and scheduled jobs. Owns the REST API." "Odoo module sol_laboratory"
                commerce = component "E-commerce" "Customers, quotations, orders, prices, invoices, payments, support and the customer portal." "Odoo module sol_commerce"
                onboarding = component "Onboarding" "Reads trusted sources and stages master data for an administrator to review." "Odoo module sol_onboarding"
                assistant = component "Assistant" "Answers people about their work and acts for them through declared operations, with their permissions." "Odoo module sol_assistant"
                theme = component "Medilab Theme" "Colours, navigation, icons and login page of the back office and the portal." "Odoo module sol_theme"
                platform = component "Odoo Platform" "The Odoo apps the modules build on: ORM, web, mail, portal, employees, calendar, sales, invoicing and payments." "Odoo 20 Community apps" {
                    tags "Platform"
                }
            }

            database = container "Database" "Business data of every module." "PostgreSQL 18" {
                tags "Database"
            }

            filestore = container "Filestore Bucket" "Content of laboratory files and attachments." "S3 object storage" {
                tags "Bucket"
            }

            releases = container "Release Bucket" "Signed releases of Medilab Mobile and their catalog." "S3 object storage" {
                tags "Bucket"
            }

            editor = container "Document Editor" "Edits test report drafts and templates in the browser." "ONLYOFFICE Document Server"
        }

        # System context
        customer -> medilab "Orders tests, pays and reads test reports"
        sales -> medilab "Writes quotations and confirms orders"
        headOfSales -> medilab "Approves quotations and cancellations"
        accountant -> medilab "Posts invoices and confirms payments"
        sampleDeliveryStaff -> medilab "Collects, receives and hands over samples"
        tester -> medilab "Enters results and keeps laboratory files"
        headOfDepartment -> medilab "Assigns tasks and approves results"
        labHead -> medilab "Signs test reports"
        administrator -> medilab "Keeps master data, people and settings"
        subcontractor -> medilab "Uploads subcontracted results"

        medilab -> paymentGateway "Requests payment links and payment status"
        paymentGateway -> medilab "Notifies of payments"
        medilab -> emailService "Sends e-mail"
        emailService -> medilab "Reports delivery status"
        medilab -> signatureProvider "Has PDFs signed and reads the certificate"
        medilab -> pushService "Sends pushes to phones"
        medilab -> languageModel "Sends conversations of the assistant"
        medilab -> trustedSources "Reads public pages"

        # People and containers
        customer -> medilab.web "Orders, pays and reads reports in the portal"
        subcontractor -> medilab.web "Uploads results in the portal"
        sales -> medilab.web "Writes quotations and confirms orders"
        headOfSales -> medilab.web "Approves quotations and cancellations"
        accountant -> medilab.web "Posts invoices and confirms payments"
        administrator -> medilab.web "Keeps master data, people and settings"
        sampleDeliveryStaff -> medilab.web "Plans collections and receives samples"
        tester -> medilab.web "Claims tasks and enters results"
        headOfDepartment -> medilab.web "Assigns tasks and approves results"
        labHead -> medilab.web "Signs test reports"

        sampleDeliveryStaff -> medilab.mobile "Scans labels and takes handover signatures"
        tester -> medilab.mobile "Enters and signs results at the bench"
        headOfDepartment -> medilab.mobile "Signs results and change requests"
        labHead -> medilab.mobile "Signs test reports"
        tester -> medilab.sync "Saves instrument and result files"

        # Clients and the Odoo server
        medilab.web -> medilab.odoo.laboratory "Reads and changes laboratory documents" "JSON-RPC, HTTPS, WebSocket"
        medilab.web -> medilab.odoo.commerce "Reads and changes sales documents, uses the portal" "JSON-RPC, HTTPS"
        medilab.web -> medilab.odoo.onboarding "Starts collections and reviews staged records" "JSON-RPC, HTTPS"
        medilab.web -> medilab.odoo.assistant "Sends messages and confirms actions" "JSON, HTTPS"
        medilab.web -> medilab.odoo.theme "Loads styles and templates" "SCSS and QWeb assets"
        medilab.web -> medilab.editor "Opens the editor on a draft" "HTTPS, WebSocket"

        medilab.sync -> medilab.odoo.laboratory "Signs in as a device, lists folders and changes, registers versions" "REST, JSON, HTTPS"
        medilab.sync -> medilab.filestore "Uploads and downloads file content with presigned addresses" "S3 API, HTTPS"
        medilab.mobile -> medilab.odoo.laboratory "Signs in as a device and calls the routes of each feature" "REST, JSON, HTTPS"
        medilab.mobile -> medilab.releases "Downloads signed updates" "HTTPS"

        # Inside the Odoo server
        medilab.odoo.commerce -> medilab.odoo.laboratory "Creates test requests from confirmed orders; uses permissions, notifications, audit trail and jobs" "Python, Odoo ORM"
        medilab.odoo.onboarding -> medilab.odoo.laboratory "Writes accepted records as master data; uses jobs and permissions" "Python, Odoo ORM"
        medilab.odoo.assistant -> medilab.odoo.laboratory "Runs declared operations as the signed-in person" "Python, Odoo ORM"
        medilab.odoo.laboratory -> medilab.odoo.platform "Extends employees, calendar, portal and mail" "Python, Odoo ORM"
        medilab.odoo.commerce -> medilab.odoo.platform "Extends sales orders, invoices and payment providers" "Python, Odoo ORM"
        medilab.odoo.theme -> medilab.odoo.platform "Overrides web, mail and portal templates" "QWeb, SCSS"
        medilab.odoo.platform -> medilab.database "Reads from and writes to" "SQL, psycopg"

        # Odoo server and the other containers
        medilab.odoo.laboratory -> medilab.filestore "Stores and verifies file content, presigns addresses" "S3 API, HTTPS"
        medilab.odoo.laboratory -> medilab.releases "Reads the catalog of mobile releases" "HTTPS"
        medilab.odoo.laboratory -> medilab.editor "Gives signed editing sessions" "HTTPS, JWT"
        medilab.editor -> medilab.odoo.laboratory "Calls back with the saved document" "HTTPS, JWT"
        medilab.editor -> medilab.filestore "Reads and writes drafts" "HTTPS"

        # Odoo server and external systems
        medilab.odoo.commerce -> paymentGateway "Requests payment links and polls pending payments" "HTTPS, JSON"
        paymentGateway -> medilab.odoo.commerce "Sends signed payment notifications" "Webhook, HTTPS"
        medilab.odoo.platform -> emailService "Sends queued e-mail" "SMTP, TLS"
        emailService -> medilab.odoo.laboratory "Sends delivery events" "Webhook, HTTPS"
        medilab.odoo.laboratory -> signatureProvider "Has PDFs signed and reads the certificate" "HTTPS, JSON"
        medilab.odoo.laboratory -> pushService "Sends pushes" "FCM HTTP v1"
        medilab.mobile -> pushService "Registers the phone and receives pushes" "FCM"
        medilab.odoo.assistant -> languageModel "Sends the conversation and operation answers" "Bedrock API, HTTPS"
        medilab.odoo.onboarding -> trustedSources "Fetches public pages" "HTTPS"
    }

    views {
        systemContext medilab "C1-SystemContext" "The people who use MediLab and the systems it depends on." {
            include *
            autoLayout tb 300 200
        }

        container medilab "C2-Container" "The applications and data stores of MediLab." {
            include *
            autoLayout lr 400 60
        }

        component medilab.odoo "C3-OdooServerComponents" "The modules of the Odoo server and what each connects to." {
            include *
            autoLayout tb 300 200
        }

        styles {
            element "Element" {
                color #ffffff
                fontSize 22
            }
            element "Person" {
                shape Person
                background #08427b
            }
            element "External Person" {
                background #686868
            }
            element "Software System" {
                background #1168bd
            }
            element "External" {
                background #8a8a8a
            }
            element "Container" {
                background #438dd5
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Platform" {
                background #c9dcf0
                color #000000
            }
            element "Browser" {
                shape WebBrowser
            }
            element "Desktop" {
                shape Window
            }
            element "Mobile" {
                shape MobileDevicePortrait
            }
            element "Database" {
                shape Cylinder
            }
            element "Bucket" {
                shape Folder
            }
            relationship "Relationship" {
                fontSize 20
                thickness 2
            }
        }
    }

}
