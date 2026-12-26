room_types.json    BidLine's room-type model, made with BidLine's own code (app/roomsense.py reads it).

Trained on:  ResPlan, 17,000 residential floor plans, by the ResPlan authors, https://github.com/m-agour/ResPlan
License:     LICENSE in that repository: Creative Commons Attribution 4.0 (CC BY 4.0). An older croissant.json in the same
             repository, describing the Kaggle copy, says CC BY-NC-SA 4.0. Treat this file as noncommercial until the
             authors settle which one applies.
And on:      Swiss Dwellings 1.0.0, by Standfest, Franzen, Schroeder and others (Archilyse AG), CC BY 4.0,
             https://zenodo.org/records/7070952
Tested on:   plans and buildings kept out of training: 91% right on ResPlan, 77% on Swiss Dwellings.
Changes:     plans were redrawn as sheets, read back by BidLine, and only room sizes and connections were kept.
             No plan, drawing or code is in BidLine.
To remove:   delete room_types.json. Rooms are still found and measured; unnamed ones just get no suggested type.
