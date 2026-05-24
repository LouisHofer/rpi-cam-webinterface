# rpi-cam-webinterface
A Basler Cam is connected to a raspberry 5 and reads over usb the camera with framerate 42 fps. Then it converts that stabilised video to jpeg snapshots, those jpegs are streamed over flask server. Every 0.2s it actualises the jpeg snapshot. In Order over Ethernet can be accesed the stabilised 5fps stream
