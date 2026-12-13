# Share your protective device data with Voltverk

Voltverk is an open-source application for drawing and analysing electrical distribution networks. If you manufacture low-voltage AC or DC protective devices, please share **all available data across your full product range**, including discontinued models still in service.

[Open a manufacturer data issue](https://github.com/alexanderpett/Voltverk/issues/new?template=manufacturer.yml) or [use a blank issue](https://github.com/alexanderpett/Voltverk/issues/new). A product family and a public catalogue link are enough to start. Existing exports are welcome in their original format, including spreadsheets, CSV, XML, JSON and ETIM xChange. Corrections to individual products are welcome too.

## Why contribute?

Engineers can find your products where they select protection and compare curves. The public library can be updated independently of the Windows application. Your engineers can review the published profiles, trace each value to a revision and correct a whole family in one contribution. We can start with the export you already maintain. We identify missing evidence and keep it separate from documented limits.

## Why the details matter

For one [24 V DC electronic breaker](https://github.com/alexanderpett/Voltverk/blob/verndata/devices/v-phoenix-2905744-4A.json) set to 4 A, the published shutdown time is 29.5–30.5 s at 5.2 A. The faster 5–50 ms band starts **above** 5.2 A. Your original thresholds and tolerances help engineers see exactly where the behaviour changes.

## What to share

We welcome fuses, miniature, moulded-case and air circuit breakers, residual current devices, motor protection, relays, electronic trip units, multi-channel electronic protection and other low-voltage devices. Please include whatever you have, even for functions the [current library](https://github.com/alexanderpett/Voltverk/tree/verndata) cannot yet represent.

- **Variants and ratings.** Order codes, models, trip units, firmware, ratings, pole connections, AC frequency or DC polarity, voltage ranges, breaking capacities and applicable standards.
- **Settings.** Ranges, steps, defaults, disabled modes and dependencies. Identify channel settings, shared module limits and current limiting behaviour.
- **Time–current data.** Curves, equations or test points with units, valid ranges, tolerances and trip or no-trip thresholds. Distinguish typical values from guaranteed limits and identify trip, pre-arcing and total clearing times separately.
- **Conditions and coordination.** Temperature, prior loading, supply and test conditions, derating, peak let-through current, I²t and tested selectivity or backup protection tables for exact device pairs.

Link each dataset to its source, revision and relevant page or table. Please link to the licence or explain whether we may convert and publicly redistribute the data and how to credit you. If rights are unclear, share only a public link and describe what is available. Keep confidential files and customer data out of public issues and pull requests.

## Optional pull request

For a direct contribution, target the **verndata** branch. Use one JSON file per variant or channel setting under `devices/`. See the [schema](https://github.com/alexanderpett/Voltverk/blob/verndata/device.schema.json) and [AC example](https://github.com/alexanderpett/Voltverk/blob/verndata/devices/v-SE-A9F74316.json). Run this check from the branch root with Python 3.11 or newer. Substitute your filename.

```sh
python vern_exchange.py devices/v-SE-A9F74316.json
```

The [ETIM xChange 2.0 tool](https://github.com/alexanderpett/Voltverk/blob/verndata/vern_etim.py) can draft selected product fields for review. Include source links and reuse terms in the pull request. Maintainers review the evidence and build the catalogue index for release.
