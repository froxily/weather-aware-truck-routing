# Weather-Aware Truck Routing

A React and Django web app that helps a truck driver choose the safest of three routes, based on weather, load weight and travel time.

**Live app:** https://weather-aware-truck-routing-puce.vercel.app

![A storm on the New England coast: the app recommends the inland route](docs/screenshot.png)

The driver enters an origin, a destination, a departure time and a load weight. The app then:

- finds three different truck routes
- places a checkpoint every 10, 25 or 50 miles and works out when the truck arrives there
- reads the forecast for each checkpoint at that arrival time and gives it a risk level
- recommends a route and says why in one or two sentences
- shows the routes, checkpoints, arrival times and summaries on a map
- shades the trip corridor with the weather for any time in the next 48 hours

No API keys or accounts are needed.

## Run it

You need Python 3.12 or newer and Node 22 or newer. Use two terminals.

**Terminal 1, the API:**

```
cd backend
python -m venv .venv
.venv\Scripts\activate          (Windows)
source .venv/bin/activate       (macOS or Linux)
pip install -r requirements-dev.txt
python manage.py runserver
```

**Terminal 2, the web page:**

```
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and press one of the example trips.

**Or run it all with Docker** and open http://localhost:8000:

```
docker build -t truck-routing .
docker run -p 8000:8000 truck-routing
```

**Hosting.** The live app runs on Vercel. `vercel.json` sets up two services: the React site, and the Django API under `/api/`. The only setting it needs is `DJANGO_ALLOWED_HOSTS`.

**Tests and checks:**

```
cd backend && pytest && ruff check .
cd frontend && npm test && npm run lint && npm run build
```

## How it works

1. **Routes** (`backend/trips/options.py`). Valhalla returns the best truck route and up to two alternatives. If that gives fewer than three clearly different routes, the app asks for detours that pass a main road well to the left or right of the first route. Every option is a real route from the routing API.
2. **Arrival times** (`schedule.py`, `checkpoints.py`). Each road section has its own speed, so a slow city street and a fast interstate are timed separately. Legal rest stops are added.
3. **Weather** (`providers/open_meteo.py`). One download covers all checkpoints and the heatmap. Each checkpoint uses the hour when the truck gets there.
4. **Risk** (`risk.py`). The rules from the brief, kept in this one file. The browser never decides a risk level.
5. **Recommendation** (`ranking.py`). Fewest Severe miles, then fewest High miles, then lowest average risk, then shortest time.
6. **Map and slider** (`frontend/src/map/`). The browser gets all 49 hours of weather with the plan. For each trip it works out once which forecasts affect each pixel, so moving the slider only redraws a small image. It makes no network call.

`backend/trips/planner.py` runs steps 1 to 5 in order and is the best file to read first.

## Choices where the brief was open

| Question | Choice | Why |
| --- | --- | --- |
| A value on an edge shared by two levels, such as rain of 0.25 | It takes the higher level | The safer reading |
| Rain of exactly 1.00 or snow of exactly 3.0 | Severe | The table says No Travel is *above* these values |
| Wind between two whole numbers, such as 34.6 mph | Moderate until it reaches 35 | Values are not rounded before they are checked |
| A route with any No Travel stretch | Never recommended. It is ranked after every open route | The brief does not rank these miles, and a closed road is worse than a severe one |
| Every route has a No Travel stretch | No recommendation. The app says not to leave yet | There is no safe answer to give |
| Several conditions at one checkpoint | The worst one sets the level | A calm wind does not make heavy snow safer |
| Miles at a risk level | A checkpoint speaks for the road halfway to each neighbour | The miles add up to the exact route length |
| Average risk | Low is 0 and No Travel is 4, weighted by miles, to two decimals | The ranking compares the same number the driver sees |
| Balancing risk and time | Average risks within 0.05 count as equal, so the shorter trip wins. Severe and High miles are always strict | Otherwise a trip 16 hours longer can win on 0.01 against 0.02 |
| "Wind" | Sustained wind. Gusts are shown but do not set the level | The table gives one wind value, and forecasts call sustained wind "wind speed" |
| "Rain" | Steady rain plus showers | The weather service reports them separately |
| Travel time | Includes legal rest: 30 minutes after 8 hours of driving and 10 hours after 11 hours. It can be turned off | Without rest, arrival times on day two are many hours wrong, and so is the weather |
| Truck speed | At most 65 mph | A common speed limiter setting |
| Hour 0 on the slider | The departure hour, not the current hour | The heatmap then matches the trip, and a marker shows the truck at that moment |
| Time zones | Departure is in the origin's local time. Each arrival is in the checkpoint's local time | That is the clock the driver will see |
| A trip that ends after the forecast does | Refused, with the last possible date | Missing weather must never look like safe weather |

## Services

| Need | Service | Notes |
| --- | --- | --- |
| Truck routes | [Valhalla](https://valhalla1.openstreetmap.de), run by FOSSGIS | Uses the truck's size and its weight including the load |
| Backup routes | [OSRM](https://project-osrm.org) | For trips over about 850 miles in a straight line, or when Valhalla is down |
| Weather | [Open-Meteo](https://open-meteo.com) | Hourly, 16 days ahead |
| Place search | [Photon](https://photon.komoot.io) | Suggests places while you type |
| Map | [OpenFreeMap](https://openfreemap.org) with MapLibre GL | |

Map data is from OpenStreetMap contributors.

## Limits

- **Long trips use the backup router.** The free truck server refuses routes over 1,500 km. For longer trips the app uses general roads, shows a note and cannot check truck limits such as low bridges.
- **The free weather service has limits:** 600 places a minute, 5,000 an hour and 10,000 a day. A typical trip needs 100 to 250 places. Answers are cached for an hour. If the minute limit is reached, the app waits and tries again.
- **Very long trips with a 10 mile interval** share one forecast between neighbouring checkpoints to stay within that limit.
- **Some trips have fewer than three real choices**, for example a very short trip or a single road. The app then shows what exists and says so.
- **Rest stops** assume a driver who starts fully rested. The app does not look for a truck stop or track the weekly hour limits.
- **Fog, ice and road closures** are not in the brief's rules, so they are not scored.
- The free servers are shared, so a new trip takes about 5 to 12 seconds. A repeated trip takes about one second.

## Tests

The backend tests cover every edge of the risk table and load rules, rest stops and arrival times, checkpoint spacing, the full recommendation order, No Travel handling, choosing three different routes, matching weather to the right hour, time zones, and what happens when a service fails. The frontend tests cover the heatmap maths, dates and labels. No test uses the network.

© 2026 Akshat Mishra
