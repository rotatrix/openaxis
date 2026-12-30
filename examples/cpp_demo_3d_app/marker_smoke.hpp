#pragma once
#include "integration.hpp"
#include <GLFW/glfw3.h>

// Exercise the public session and the native depth-tested render pass in a hidden GLFW window.
inline void run_marker_smoke(MyApplication &app, MyOpenAxisIntegration &integration, GLFWwindow *window) {
    int fw, fh;
    glfwGetFramebufferSize(window, &fw, &fh);
    glViewport(0, 0, fw, fh);
    app.framebuffer_height = fh;
    app.logical_to_framebuffer = 1;
    app.selected = 0;
    app.begin_edit();
    auto &session = *integration.session;
    const auto facing = Quat::from_rotvec(app.camera.r);
    const Vec3 primary = app.camera.t + facing.rotate({-.24,0,-3});
    const Vec3 anchor = app.camera.t + facing.rotate({0,0,-3});
    const Vec3 object = app.camera.t + facing.rotate({.24,0,-3});
    auto start = [&](int id) {
        session.receive({{"type","motion_start"},{"gesture_id",id}});
        session.receive({{"type","request"},{"id",id},{"method","navigation.query"},
                         {"params",{{"gesture_id",id},{"values",{"camera.pose","object.pose"}}}}});
        session.receive(message_value(CameraPivot{id,primary,anchor}));
        session.receive(message_value(ObjectPivot{id,object}));
        integration.scheduler.drain();
    };
    auto draw = [&] { app.render(); glFinish(); };
    auto color_count = [&](Vec3 point, MarkerColor color) {
        auto p = app.project(point).value();
        int x = int(p[0]*fw/app.width), y = fh-1-int(p[1]*fh/app.height);
        std::array<std::uint8_t, 32*32*4> pixels{};
        glReadPixels(x-16,y-16,32,32,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
        int count = 0;
        for (std::size_t i=0; i<pixels.size(); i+=4)
            if (std::equal(color.begin(),color.end(),pixels.begin()+i)) ++count;
        return count;
    };
    auto require = [](bool ok, const char *what) { if (!ok) throw std::runtime_error(what); };
    start(7);
    auto pose = pose_value(app.camera);
    const Vec3 shifted = app.camera.t + facing.rotate({.06,0,0});
    pose["t"] = vector_value(shifted);
    pose["type"] = "camera.pose"; pose["gesture_id"] = 7; pose["seq"] = 1;
    session.receive(pose);
    auto object_pose = pose_value(app.meshes[0].pose);
    object_pose["t"][0] = app.meshes[0].pose.t.x + .25;
    object_pose["type"] = "object.pose"; object_pose["gesture_id"] = 7; object_pose["seq"] = 1;
    session.receive(object_pose);
    integration.scheduler.drain();
    require((app.camera.t-shifted).length()<1e-8 && app.meshes[0].pose.t.x == object_pose["t"][0], "camera/object gesture writes");
    draw();
    const MarkerColor green{0,255,0}, cyan{0,255,255}, red{255,32,16};
    int normal = color_count(primary, green), ticks = color_count(anchor, cyan);
    require(normal > 35 && ticks >= 4 && color_count(object, green)>35, "missing default framebuffer markers");
    app.logical_to_framebuffer = 2;
    draw();
    int doubled = color_count(primary, green);
    require(doubled > 3*normal && doubled < 5*normal, "logical marker scaling");
    app.logical_to_framebuffer = 1;
    Value style = {{"color",red},{"inner_radius_px",0},{"outer_radius_px",7},{"outline_color",{0,0,0}},{"outline_width_px",1}};
    session.receive(message_value(NavigationMarkerStyles{ {{"pivot",style}} }));
    integration.scheduler.drain(); draw();
    int resized = color_count(primary, red);
    require(resized > 2*normal && color_count(object, red)>2*normal && color_count(anchor, cyan)==ticks, "stationary redraw");
    session.receive({{"type","motion_end"},{"gesture_id",7}});
    integration.scheduler.drain(); draw();
    require(color_count(primary,red)==0 && color_count(anchor,cyan)==0 && color_count(object,red)==0, "retired framebuffer markers");
    std::cout << "Framebuffer pixels: pivot 1x=" << normal << ", 2x=" << doubled << ", anchor=" << ticks
              << ", stationary restyle=" << resized << ", gesture-end=0\n";
    start(8); // Leave the resolved markers visible in the smoke screenshot.
}
