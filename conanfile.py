import os

from conan import ConanFile
from conan.tools.cmake import CMake, CMakeDeps, CMakeToolchain, cmake_layout
from conan.tools.files import get


class LibevhtpConan(ConanFile):
    name = "libevhtp"
    version = "1.2.18"
    description = "NVIDIA Triton-patched libevhtp flexible HTTP server library"
    license = "BSD-3-Clause"
    url = "https://github.com/mc-nv/libevhtp"
    topics = ("http", "libevent", "triton")
    settings = "os", "compiler", "build_type", "arch"
    options = {
        "shared": [True, False],
        "fPIC": [True, False],
        "enable_tracing": [True, False],
    }
    default_options = {
        "shared": False,
        "fPIC": True,
        "enable_tracing": False,
    }

    # Without fPIC the static library cannot be linked into a shared object, and
    # server/src/python/tritonfrontend builds exactly that -- a Python extension
    # module -- so the link fails with "relocation R_X86_64_PC32 against symbol
    # `stderr' can not be used when making a shared object". CMakeToolchain turns
    # this option into CMAKE_POSITION_INDEPENDENT_CODE.
    def config_options(self):
        if self.settings.os == "Windows":
            del self.options.fPIC

    def configure(self):
        if self.options.shared:
            self.options.rm_safe("fPIC")

    # Pinned to the commit that restores evhtp_request::chunk_count, which
    # server/src/http_server.cc:319 increments. The previous pin predated that
    # fix, so the package built cleanly and only failed in the consumer.
    # Update this SHA when a new tag is cut on mc-nv/libevhtp.
    _commit = "d3f88fb002dde087b2bd2a342107a6880c8def15"

    def requirements(self):
        self.requires("libevent/2.1.12")

    def source(self):
        get(
            self,
            f"https://github.com/mc-nv/libevhtp/archive/{self._commit}.tar.gz",
            strip_root=True,
        )

    def layout(self):
        cmake_layout(self, src_folder=".")

    def generate(self):
        deps = CMakeDeps(self)
        deps.generate()

        tc = CMakeToolchain(self)
        tc.variables["EVHTP_DISABLE_REGEX"] = True
        tc.variables["EVHTP_DISABLE_SSL"] = True
        # third_party/CMakeLists.txt builds with this on; without it the
        # contiguous-body path Triton's HTTP endpoint relies on is compiled out.
        tc.variables["EVHTP_TRITON_ENABLE_HTTP_CONTIGUOUS"] = True
        tc.variables["EVHTP_TRITON_ENABLE_TRACING"] = self.options.enable_tracing
        tc.variables["BUILD_SHARED_LIBS"] = self.options.shared

        # libevhtp ships cmake/FindLibEvent.cmake, which calls bare find_path()
        # and find_library() with no hints, so it only searches CMAKE_PREFIX_PATH.
        # Conan puts the generators folder there, not the package root, so the
        # headers are invisible and the build dies on
        # "event2/event.h: No such file or directory".
        #
        # The module also expects a monolithic `event` library, which the Conan
        # package does not produce -- it ships event_core, event_extra and
        # event_pthreads only. Leaving LIBEVENT_LIBRARY unset would put
        # "LIBEVENT_LIBRARY-NOTFOUND" into LIBEVENT_LIBRARIES and break the link.
        #
        # Pre-seeding the cache variables the module would otherwise discover
        # settles both. third_party avoided this by pointing CMAKE_PREFIX_PATH at
        # its own libevent install tree, which did contain a monolithic library.
        libevent = self.dependencies["libevent"].cpp_info
        incdir = libevent.includedirs[0].replace("\\", "/")
        libdir = libevent.libdirs[0].replace("\\", "/")

        def _lib(stem):
            for ext in (".a", ".so", ".dylib"):
                candidate = os.path.join(libdir, f"lib{stem}{ext}")
                if os.path.exists(candidate):
                    return candidate.replace("\\", "/")
            return ""

        # CMakeLists.txt line 62 calls find_package(Libevent REQUIRED), which
        # resolves to the Conan-generated config package rather than running
        # FindLibEvent.cmake -- so the module's variables are never populated.
        # Lines 63-64 then consume the *plural* LIBEVENT_LIBRARIES and
        # LIBEVENT_INCLUDE_DIRS, which is what actually has to be set here. The
        # singular forms are seeded too, in case the module does run.
        _libs = [
            lib
            for lib in (_lib("event_core"), _lib("event_extra"), _lib("event_pthreads"))
            if lib
        ]

        tc.cache_variables["LIBEVENT_INCLUDE_DIR"] = incdir
        tc.cache_variables["LIBEVENT_INCLUDE_DIRS"] = incdir
        # No monolithic library exists; event_core carries the core symbols.
        tc.cache_variables["LIBEVENT_LIBRARY"] = _lib("event_core")
        tc.cache_variables["LIBEVENT_CORE"] = _lib("event_core")
        tc.cache_variables["LIBEVENT_EXTRA"] = _lib("event_extra")
        tc.cache_variables["LIBEVENT_THREAD"] = _lib("event_pthreads")
        tc.cache_variables["LIBEVENT_LIBRARIES"] = ";".join(_libs)
        tc.generate()

    def build(self):
        cmake = CMake(self)
        cmake.configure()
        cmake.build()

    def package(self):
        CMake(self).install()

    def package_info(self):
        self.cpp_info.set_property("cmake_file_name", "libevhtp")
        self.cpp_info.set_property("cmake_target_name", "libevhtp::evhtp")
        self.cpp_info.libs = ["evhtp"]
