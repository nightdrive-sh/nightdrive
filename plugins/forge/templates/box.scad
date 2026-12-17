// Box with a lid
// Sizes are the room inside. The lid is printed beside the box and slips into it
// Icon: package
// Print: Box {width} × {depth} × {height}

// Width (mm)
width = 80; // [15:1:200]
// Depth (mm)
depth = 50; // [15:1:95]
// Height (mm)
height = 30; // [8:1:200]
// Walls (mm)
wall = 1.6; // [1.2:0.4:4]

/* [Hidden] */
$fn = 48;
corner = 3;             // the inside's corners
floor = 1.2;
play = 0.25;            // between the lid's rim and the walls, on each side: it slips in and stays
rim = 4;

module room(grow = 0) offset(r = corner + grow) translate([corner, corner]) square([width - 2 * corner, depth - 2 * corner]);

module box() {
    linear_extrude(floor) room(wall);
    // From the bottom up, around the floor and through it: walls and floor are one body
    linear_extrude(floor + height) difference() { room(wall); room(); }
}

// Upside down: its flat top on the bed, the rim up
module lid() {
    linear_extrude(floor) room(wall);
    linear_extrude(floor + rim) difference() { room(-play); room(-play - 1.6); }
}

box();
translate([0, depth + 2 * wall + 6, 0]) lid();
