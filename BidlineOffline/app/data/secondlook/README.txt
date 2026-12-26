walls_cubicasa.onnx   A second look at a floor plan: for every dot of a picture of the plan, how likely it is wall, window or door.
                      app/secondlook.py runs it and marks places where it sees wall and BidLine's own reader found none. It only
                      asks ("is there a wall here?") on the Fix the walls page. It never adds a wall and never changes a price.

NONCOMMERCIAL. NOT BIDLINE'S OWN WORK. These are the published weights of the CubiCasa5K model (Kalervo, Ylioinas, Haikio, Karhu,
Kannala: "CubiCasa5K: A Dataset and an Improved Multi-Task Model for Floorplan Image Analysis", 2019,
https://github.com/CubiCasa/CubiCasa5k), trained by its authors on the CubiCasa5K plans and licensed by them
Creative Commons Attribution-NonCommercial 4.0 (CC BY-NC 4.0). For private, noncommercial use only.

To remove:     delete walls_cubicasa.onnx (or this folder). BidLine then works as before, without the second look.
Changes:       the weights were not retrained. The file was only converted to ONNX so that it runs without PyTorch, and its
               output was cut down to the three likelihoods named above. None of that project's code is in BidLine.
Needs:         the onnxruntime package (MIT license). Without it the second look is switched off.
