package app.leximeet.core;

import java.util.Map;

// 保持握手中的 frameworkMs 字段，记录数据库、领域服务和回环网关的完整初始化时间。
final class StartupTiming {
  private final long mainStartedNanos;
  private long frameworkStartedNanos;
  private volatile double frameworkMs;
  private volatile double readyMs;

  StartupTiming(long mainStartedNanos) {
    this.mainStartedNanos = mainStartedNanos;
  }

  void frameworkStarting() {
    frameworkStartedNanos = System.nanoTime();
  }

  void frameworkReady() {
    frameworkMs = milliseconds(System.nanoTime() - frameworkStartedNanos);
  }

  void ready() {
    readyMs = milliseconds(System.nanoTime() - mainStartedNanos);
  }

  Map<String, Object> snapshot() {
    return Map.of(
        "frameworkMs",
        frameworkMs,
        "readyMs",
        readyMs,
        "framework",
        "JDK 21",
        "javaVersion",
        System.getProperty("java.version"));
  }

  static double milliseconds(long nanos) {
    return Math.round(nanos / 1_000.0) / 1_000.0;
  }
}
