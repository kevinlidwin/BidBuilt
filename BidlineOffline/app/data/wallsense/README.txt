walls.npz      BidLine's wall reader model, made with BidLine's own code (app/wallsense.py reads it).

NONCOMMERCIAL. Trained on FloorPlanCAD (https://floorplancad.github.io/): its annotations are licensed CC BY-NC 4.0 by
the FloorPlanCAD authors, who state that they do not own the copyright of the drawings. For private, noncommercial use only.

To remove:     delete this folder's walls.npz. BidLine then finds walls with the plain rule in app/geometry.py, as before.
Changes:       plans were turned into measurements of each pair of parallel lines and what surrounds it; copies with other
               wall thicknesses and with hatching drawn in the walls or tiles drawn on the floor were added. No drawing or code is in BidLine.
Inside:        two pairs of trees, both trained on the drawings below; their answers are averaged for walls up to 16 in.
Trained on:    7,369 drawings of 866 projects, from the published training parts train-00 and train-01.
Tested on:     drawings of projects kept out of training; the scores are in the change list.

scans.npz      The same reader for scanned plans, used on sheets that are one picture (app/scanlines.py finds the lines).
               NONCOMMERCIAL, trained on the same FloorPlanCAD drawings: 3,923 and 4,406 of them were drawn on paper-colored
               pictures with tilt, blur, specks, names, dimensions and deck boards added, and read back. Two pairs of trees, averaged.
To remove:     delete scans.npz. Scans are then read with walls.npz, which finds fewer of their walls.
