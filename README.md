# ADORA — Vietnam Travel Planning

ADORA helps travelers turn an interest in Vietnam into a trip they can review and revise. It brings destination discovery, preferences, and day-by-day planning into one experience, with a clear distinction between researched information, travel estimates, and the cost of ADORA’s planning service.

[Explore ADORA](https://adora-system-five.vercel.app) · [Read the product case study](https://billytran-portfolio.netlify.app/en/work/adora-vietnam-travel-planning)

![Live ADORA public homepage showing the Vietnamese navigation bar and sunrise highlands wordmark hero](assets/readme/adora-live-hero.webp)

_Live capture of the public ADORA homepage (Vietnamese UI: Khám phá / Explore, Điểm đến / Destinations, Hành trình / Journeys, Trải nghiệm / Experiences, Chuyến đi mẫu / Sample trips, Đăng nhập / Sign in, Trợ lý ADORA / ADORA assistant)._

## From a destination idea to a workable day

A destination can suit a traveler’s interests and still make for a difficult trip. Opening hours, transfers, arrival and departure times, group size, and pace shape what fits. Published prices can also be incomplete or conditional. ADORA’s guided discovery helps travelers explore regions and experiences, while the itinerary workspace turns a selection into a plan with time, cost, and travel assumptions they can inspect.

## The engineering behind the journey

### Make more places discoverable than schedulable

Some places are useful to research even when a visit would require a permit, a boat transfer, or a timing model the planner cannot support. The application’s reviewed attraction catalog is a versioned artifact with stable identifiers and linked source records. The backend validates the artifact and assigns eligible stops to the planner while keeping discovery-only places available for reading. Visiting information records the basis for opening hours and ticket prices and represents unknowns explicitly. The research tooling and development seed catalog have separate roles from the application’s published catalog.

### Turn preferences into a schedule a traveler can revise

Matching interests produces candidates for a trip. The scheduling layer then allocates eligible stops to days, estimates time between them, and checks visit durations and known opening hours against the day’s available window. A schedule that cannot fit returns constraints or adjustments the traveler can consider. A saved journey retains its proposal and the catalog version behind it, giving later revisions a specific plan to work from. Transfer times and travel costs are planning estimates.

![ADORA archival journey workspace plate showing a 4-day Da Lat itinerary, a coordinate reference map, and a pre-approval adjustment proposal](assets/readme/adora-journey-atlas.webp)

_December 2026 local demonstration archival capture previously published on the BILLY Museum case study (Vietnamese UI). Shows the Da Lat journey workspace after approval, a reference coordinate diagram, and a pre-approval adjustment proposal; not a verification of live deployment parity, model availability, or payment settlement. Map data attribution: © OpenStreetMap contributors · Geofabrik extract · [ODbL 1.0](https://www.openstreetmap.org/copyright)._

### Give the concierge the same planning rules

Travelers can express a preference or ask for a change in natural language. In source, the concierge can call Gemini when configured and the traveler consents. Its server-side tools use catalog and itinerary services to propose changes, and a validation step reconciles the response with the underlying planning facts. A labeled fallback uses those services when the model is unavailable or consent is absent. Saving a proposed journey requires the traveler’s confirmation.

### Price the planning service from a saved journey

Travel estimates and a planning-service charge serve different purposes. The backend derives a quote from a saved, eligible journey and calculates the service fee separately. The order and document workflow associates the quote with the traveler and controls access to the resulting planning dossier and receipt. The source includes VietQR and SePay handling for the service fee. Transport and accommodation selections represent planning options and estimated costs.

## How the applications fit together

The Next.js web application presents discovery, the journey workspace, and administration. A FastAPI service owns travel rules, customer identity, saved journeys, quotes, and documents. PostgreSQL with PostGIS supports relational and geographic queries, and Redis supports service concerns such as rate limiting. FastAPI’s OpenAPI contract generates the shared TypeScript client types. The repository also contains an Expo mobile foundation for working with the API.

## Delivery evidence

The hosted homepage and guided discovery page are available on the public site. The product case study includes historical local demonstrations of itinerary planning and simulated cost changes. The [source CI run](https://github.com/BillNotAGamer/adora-system/actions/runs/51230936980) recorded successful JavaScript, API, database, and backend-container jobs at that commit. The [reviewed source revision](https://github.com/BillNotAGamer/adora-system/commit/667b9a8d36ecd3170787fa9de2063828bc596047) documents the concierge and service-commerce implementations. Deployment parity, live model availability, and payment settlement have not been independently verified.

## Product direction and credits

Originally developed as a software engineering graduation project, ADORA is a travel planning product directed by Billy Tran through human-directed, AI-assisted engineering. AI-assisted tools supported research, implementation, testing, and iteration. The product uses project-generated destination illustrations. The [Expo template license](apps/mobile/LICENSE) covers the mobile starter material. Dependencies and fonts retain their respective licenses.

[Explore ADORA](https://adora-system-five.vercel.app) · [View the planning case study](https://billytran-portfolio.netlify.app/en/work/adora-vietnam-travel-planning)

See the [development guide](DEVELOPMENT.md) for local setup and verification.
