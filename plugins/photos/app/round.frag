// A photo's tile with round corners (RoundPicture.qml): the thumbnail cropped to the tile's shape, its corners cut with an
// edge a pixel wide. One quad a tile; a clip or a layer for each would be a texture of its own for every tile in sight.
// Compiled with qt6-qtshadertools: qsb --glsl "100es,120,150" --hlsl 50 --msl 12 -o round.frag.qsb round.frag
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float radius;       // in the tile's pixels
    vec2 area;          // the tile
    vec2 part;          // how much of the picture shows across and down (1: all of it)
};
layout(binding = 1) uniform sampler2D source;

void main() {
    vec2 q = abs(qt_TexCoord0 - 0.5) * area - (area * 0.5 - radius);
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - radius;
    float edge = max(fwidth(d), 0.0001);
    vec4 p = texture(source, (qt_TexCoord0 - 0.5) * part + 0.5);
    fragColor = p * (1.0 - smoothstep(-edge, 0.0, d)) * qt_Opacity;
}
