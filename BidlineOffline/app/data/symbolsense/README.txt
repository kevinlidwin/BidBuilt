symbols.npz    BidLine's symbol reader model, made with BidLine's own code (app/symbolsense.py reads it).

NONCOMMERCIAL. Trained on FloorPlanCAD (https://floorplancad.github.io/): its annotations are licensed CC BY-NC 4.0 by
the FloorPlanCAD authors, who state that they do not own the copyright of the drawings. For private, noncommercial use only.

To remove:     delete this folder's symbols.npz. BidLine then reports no recognized symbols and everything else works.
Changes:       plans were turned into measurements of each stroke and its neighbors. No drawing or code is in BidLine.
Trained on:    7,369 drawings of 866 projects, from the published training parts train-00 and train-01.
Tested on:     841 drawings of 422 projects kept out of training. Found 73% of the symbols of the kinds BidLine reports;
               86% of what it reported was right. Showers, tubs, washers and escalators did poorly and are not reported.
