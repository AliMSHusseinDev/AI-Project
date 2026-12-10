# Synthetic simulation dataset

The five JSON files in `scenarios/` contain complete terrain inputs for AI Project. Choose **Load** in the studio to open one. They contain generated geometry. There are no field measurements or third-party data licenses.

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

The same [x, y] values are used in the editor, saved JSON, feasibility checks and API results. Older files load with their coordinates intact. Their placement on screen is vertically flipped compared with the old downward-Y display. The file format and seeded trial inputs stay the same.

From the root, run `python -m Dataset.generate_dataset` with the project environment active to regenerate the five files. Recipes are in `backend/app/benchmarks.py`. The three scale maps have 1, 4 and 9 obstacles for sides 20, 40 and 60. The other maps use 0 and 10 blocks at side 40. All use seed 42. These files support the supplemental repeated benchmarks. The five GUI experiments use their own specified counts (0, 2, 0, 8, 18). Their exact environments are stored in Assessment/evidence/assessment_runs.json. The editor supports arbitrary valid maps. The JSON stores the actual coordinates so replay does not depend on a future version of the generator.
