// Hook
// For the wall, with two screws. Printed on its side, so the layers don't split under the weight
// Icon: anchor
// Print: Hook {reach} mm

// Room in the hook (mm)
reach = 30; // [10:1:80]
// Width (mm)
width = 16; // [12:1:40]
// Thickness (mm)
thick = 5; // [3:0.5:10]
// Screw hole (mm, 0 for none)
screw = 4; // [0:0.5:5]

/* [Hidden] */
$fn = 48;
bend = reach / 2 + thick / 2;           // the curve's radius, at the middle of the arm
head = 2 * screw;                       // a countersunk screw's head
above = screw > 0 ? 2 * head + 14 : 12; // the back over the curve, where the screws are
tip = reach * 0.35;

// The side of it: the back, half a ring under, and the tip
module side() {
    translate([0, 0]) square([thick, bend + above]);
    translate([bend + thick / 2, 0]) intersection() {
        difference() { circle(r = bend + thick / 2, $fn = 96); circle(r = bend - thick / 2, $fn = 96); }
        translate([-2 * bend, -2 * bend]) square([4 * bend, 2 * bend + 0.01]);
    }
    translate([2 * bend, 0]) square([thick, tip]);
    translate([2 * bend + thick / 2, tip]) circle(d = thick);
}

// Along x, from the front: the screw's way and its head's cone
module screw_hole(y) translate([0, y, width / 2]) rotate([0, 90, 0]) {
    translate([0, 0, -1]) cylinder(d = screw + 0.4, h = thick + 2);
    translate([0, 0, thick - screw / 2]) cylinder(d1 = screw + 0.4, d2 = head + 0.4 + 1, h = screw / 2 + 0.5);
}

difference() {
    linear_extrude(width) side();
    if (screw > 0) {
        screw_hole(bend + above - head / 2 - 4);
        screw_hole(bend + head / 2 + 1);
    }
}
