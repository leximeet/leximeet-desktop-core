package app.leximeet.core;

import java.time.Clock;

// 服务全部可用后才报告就绪。失败和正常关机都先停止网关，再释放数据库锁。
final class CoreApplication implements AutoCloseable {
  private final Database database;
  private final CoreServer server;
  private boolean closed;

  private CoreApplication(Database database, CoreServer server) {
    this.database = database;
    this.server = server;
  }

  static Clock businessClock(CoreOptions options) {
    if (options.testClockFile() != null && !options.profile().equals("test"))
      throw new IllegalArgumentException("可变业务时钟只允许隔离 test profile");
    return options.testClockFile() == null
        ? Clock.systemDefaultZone()
        : new FileBusinessClock(options.dataDir(), options.testClockFile());
  }

  static CoreApplication start(CoreOptions options, StartupTiming timing) throws Exception {
    timing.frameworkStarting();
    Clock clock = businessClock(options);
    Database database = new Database(options.dataDir());
    CoreServer gateway = null;
    try {
      // 配对租约始终使用真实时钟，隔离测试的业务时钟不可延长授权。
      var service =
          new LeximeetService(
              database, clock, Clock.systemDefaultZone(), new RuntimeDiagnostics(timing));
      if (options.seedCapacity() > 0)
        service.seedCapacity(options.seedCapacity(), options.seedNoteLength());
      gateway = new CoreServer(service, options.token(), options.seedDemo());
      gateway.start();
      timing.frameworkReady();
      timing.ready();
      return new CoreApplication(database, gateway);
    } catch (Exception | Error failure) {
      try (database;
          CoreServer server = gateway) {
        throw failure;
      }
    }
  }

  int port() {
    return server.port();
  }

  @Override
  public synchronized void close() throws Exception {
    if (closed) return;
    closed = true;
    try (database;
        server) {
      // try-with-resources 按声明的逆序关闭，异常时依然释放文件锁。
    }
  }
}
