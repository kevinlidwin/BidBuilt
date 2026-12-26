SOURCE CODE OF THE BUILT PARTS OF BIDLINE
=========================================
Bidline is free software under the GNU AGPL v3 or later (see ..\NOTICE.txt and ..\LICENSE.txt). Most of it is source
already: everything in ..\app is the program as written. The parts that are built from something else have their source
here:

  bidline-model-builders-source.zip
      The workbook compiler and the builders of the four compiled model windows (app\static\datacenter, gc, controls,
      retail): the Python and JavaScript, the workbooks they start from, and README.txt with the steps.

  takeoff-workbench-source.zip
      The Takeoff Workbench (app\static\takeoff). Its page is one file put together from the modules in src\ by
      build.js; README.md inside has the steps, the tests and what each tool does. To change it: edit src\, run
      "node build.js", and copy build\index.html over app\static\takeoff\index.html. The part that joins it to a
      Bidline project is src\host.js on its side and app\workbench.py on Bidline's.
      Its agent server is agent\ in the zip. The copy Bidline runs is ..\workbench-agent\ (agent\server.js,
      agent\more-tools.js, src\core.js, src\wallmodel.js); after changing those in the zip's tree, copy them
      there. app\agentserver.py is the part of Bidline that sets it up, starts it and calls it.

  bidline-source.zip   (only in copies built into a single .exe)
      Bidline's own source, zipped by packaging\build.bat, because the .exe holds no .py files of its own. In this folder
      form, ..\app is that source; the About & licenses page in Bidline zips it on request.
