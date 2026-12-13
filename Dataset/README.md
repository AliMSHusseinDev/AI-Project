# Synthetic simulation dataset

The five JSON files in `scenarios/` contain complete terrain inputs for AI Project. Choose **Load** in the studio to open one. They contain generated geometry. There are no field measurements or third-party data licenses.

The study uses `scale20.json`, `scale40.json`, and `dense40.json`. Each has an `environment` object and an `optimization` object. Loading one restores all the saved coordinates and both sets of controls. The other sample files and ordinary studio saves store only the environment.

| Field | Meaning |
|---|---|
| size | Number of cells along each side, from 20 to 100 |
| base | Collector cell [x, y]. The origin is the lower-left cell. X increases right and Y increases up. |
| obstacles | Unique IDs and integer x, y, w, h. The lower-left cell is (x, y). The rectangle extends w cells to the right and h cells upward, including its starting cell. |
| base_margin | Half-width in cells around the base center. Defaults to 0 when loading older maps. |
| spacing | Both coordinates of each automatic monitoring site and candidate sensor site must be multiples of this integer. |
| sensing, communication | Independent Euclidean radii, in cell widths |
| monitoring_mode | `automatic` (default in older files) or `manual` |
| manual_points | Unique free cell centers as [x, y] pairs, retained in both modes. Defaults to an empty list. |
| seed | Environment generator seed |

In Automatic mode every unblocked lattice point is monitored, including lattice points inside the station footprint. Sensor sites exclude that footprint. A rectangle occupies the closed area from (x − 0.5, y − 0.5) to (x + w − 0.5, y + h − 0.5). Touching the wall blocks a ray. Adjacent rectangles may share a physical boundary.

The same [x, y] values are used in the editor, saved JSON, feasibility checks and API results. Older files load with their coordinates intact. Their placement on screen is vertically flipped compared with the old downward-Y display. All seeded terrain coordinates stay the same.

The current report and script use the saved scenario files directly. Feel free to change the controls after loading. Reload the scenario to return to its saved settings.

To recreate the original sample files, run `python -m Dataset.generate_dataset` from the root with the project environment active. The generator recipes are in `backend/app/benchmarks.py`.
