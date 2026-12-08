// Cable holder
// Cables snap in from the front. Screw it on, or leave the holes out and use tape
// Icon: cable
// Print: Cable holder {count} × {cable} mm
// Brim: 3

// Cable (mm)
cable = 5; // [2:0.5:20]
// Cables
count = 3; // [1:1:8]
// Length along the cable (mm)
length = 12; // [12:1:40]
// Screw hole (mm, 0 for none)
screw = 4; // [0:0.5:5]

/* [Hidden] */
$fn = 48;
inside = cable + 0.4;
wall = max(1.6, cable * 0.18);
base = 3;
step = inside + 2 * wall + max(2, cable * 0.2);     // room for the arms to bend as a cable goes in
mouth = cable * 0.72;                               // narrower than the cable: it stays in
head = 2 * screw;                                   // a countersunk screw's head
ear = screw > 0 ? head + 4 : 0;                     // for the screw, at each end
across = count * step + 2 * ear;

module clip() translate([0, base + inside / 2]) difference() {
    union() {
        circle(d = inside + 2 * wall);
        translate([-inside / 2, -inside / 2 - base / 2]) square([inside, inside / 2]);
    }
    circle(d = inside);
    translate([-mouth / 2, 0]) square([mouth, inside]);
}

// Seen from the cable's end. It is printed standing on that end, so the arms bend along the layers, not between them
module side() {
    translate([-across / 2, 0]) square([across, base]);
    for (i = [0 : count - 1]) translate([(i - (count - 1) / 2) * step, 0]) clip();
}

module screw_hole(x) translate([x, 0, length / 2]) rotate([-90, 0, 0]) {
    translate([0, 0, -1]) cylinder(d = screw + 0.4, h = base + 2);
    translate([0, 0, base - screw / 2]) cylinder(d1 = screw + 0.4, d2 = head + 1.4, h = screw / 2 + 0.5);
}

// The clips to the front of the bed, where they are seen
rotate(180) difference() {
    linear_extrude(length) side();
    if (screw > 0) for (end = [-1, 1]) screw_hole(end * (across - ear) / 2);
}
