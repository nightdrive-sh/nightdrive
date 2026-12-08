// Name tag
// Raised letters on a rounded plate, with a hole for a key ring
// Icon: tag
// Print: {text} tag

// Text
text = "Name"; // 24
// Letter height (mm)
size = 12; // [6:1:40]
// Thickness (mm)
thickness = 3; // [2:0.5:6]
// Hole (mm, 0 for none)
hole = 4; // [0:0.5:10]

/* [Hidden] */
$fn = 32;
raised = 1.2;                   // the letters, over the plate: six layers, so a change of filament shows
edge = size * 0.2 + 1.2;        // the plate around them
tall = size * 1.75;             // from Å's ring to g's tail, so every name's plate has the same height
low = -size * 0.4;
ring = hole > 0 ? hole + 5 : 0;

// `size` is a capital's height, and OpenSCAD's nearly that (its points are 1.39 to the height of an em)
module letters() text(text, size = size, font = "Liberation Sans:style=Bold");

// The letters' own width, which 2021.01 can't tell: a tall line drawn along them covers it at every height in between
module plate() {
    offset(r = edge) offset(delta = -0.01) intersection() {
        minkowski() {
            hull() letters();
            translate([0, -2 * tall]) square([0.02, 4 * tall]);
        }
        translate([-ring, low]) square([2000, tall]);
    }
}

// The whole plate in one piece with its hole, and the letters sunk into it a little, so they are one body
linear_extrude(thickness) difference() {
    hull() {
        plate();
        if (hole > 0) translate([-edge - hole / 2, low + tall / 2]) circle(d = ring);
    }
    if (hole > 0) translate([-edge - hole / 2, low + tall / 2]) circle(d = hole);
}
translate([0, 0, thickness - 0.2]) linear_extrude(raised + 0.2) letters();
