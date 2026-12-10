.class public Lcom/sfp/privateclient/SFPCrashReporter;
.super Ljava/lang/Object;
.implements Ljava/lang/Thread$UncaughtExceptionHandler;

.field private static volatile sInstalled:Z = false
.field public static volatile sUploadStarted:Z = false

.field private final mPrevHandler:Ljava/lang/Thread$UncaughtExceptionHandler;
.field private final mFilesDir:Ljava/io/File;

.method constructor <init>(Ljava/lang/Thread$UncaughtExceptionHandler;Ljava/io/File;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/sfp/privateclient/SFPCrashReporter;->mPrevHandler:Ljava/lang/Thread$UncaughtExceptionHandler;
    iput-object p2, p0, Lcom/sfp/privateclient/SFPCrashReporter;->mFilesDir:Ljava/io/File;
    return-void
.end method

.method public static installAndUploadPending(Landroid/app/Activity;)V
    .locals 3

    if-nez p0, :cond_has_act
    return-void

    :cond_has_act
    :try_start_inst
    invoke-virtual {p0}, Landroid/app/Activity;->getFilesDir()Ljava/io/File;
    move-result-object v0
    if-nez v0, :cond_has_dir
    return-void

    :cond_has_dir
    sget-boolean v1, Lcom/sfp/privateclient/SFPCrashReporter;->sInstalled:Z
    if-nez v1, :cond_chk_upload
    const/4 v1, 0x1
    sput-boolean v1, Lcom/sfp/privateclient/SFPCrashReporter;->sInstalled:Z
    invoke-static {}, Ljava/lang/Thread;->getDefaultUncaughtExceptionHandler()Ljava/lang/Thread$UncaughtExceptionHandler;
    move-result-object v1
    new-instance v2, Lcom/sfp/privateclient/SFPCrashReporter;
    invoke-direct {v2, v1, v0}, Lcom/sfp/privateclient/SFPCrashReporter;-><init>(Ljava/lang/Thread$UncaughtExceptionHandler;Ljava/io/File;)V
    invoke-static {v2}, Ljava/lang/Thread;->setDefaultUncaughtExceptionHandler(Ljava/lang/Thread$UncaughtExceptionHandler;)V

    :cond_chk_upload
    sget-boolean v1, Lcom/sfp/privateclient/SFPCrashReporter;->sUploadStarted:Z
    if-nez v1, :cond_done
    const/4 v1, 0x1
    sput-boolean v1, Lcom/sfp/privateclient/SFPCrashReporter;->sUploadStarted:Z
    new-instance v1, Lcom/sfp/privateclient/SFPCrashReporter$1;
    invoke-direct {v1, v0}, Lcom/sfp/privateclient/SFPCrashReporter$1;-><init>(Ljava/io/File;)V
    new-instance v2, Ljava/lang/Thread;
    invoke-direct {v2, v1}, Ljava/lang/Thread;-><init>(Ljava/lang/Runnable;)V
    invoke-virtual {v2}, Ljava/lang/Thread;->start()V
    :try_end_inst
    .catch Ljava/lang/Throwable; {:try_start_inst .. :try_end_inst} :catch_done

    :catch_done
    :cond_done
    return-void
.end method

.method public uncaughtException(Ljava/lang/Thread;Ljava/lang/Throwable;)V
    .locals 5

    :try_start_wr
    iget-object v0, p0, Lcom/sfp/privateclient/SFPCrashReporter;->mFilesDir:Ljava/io/File;
    if-eqz v0, :cond_delegate
    if-eqz p2, :cond_delegate

    new-instance v1, Ljava/io/File;
    const-string v2, "sfp_crash_pending.txt"
    invoke-direct {v1, v0, v2}, Ljava/io/File;-><init>(Ljava/io/File;Ljava/lang/String;)V

    new-instance v0, Ljava/lang/StringBuilder;
    invoke-direct {v0}, Ljava/lang/StringBuilder;-><init>()V

    const-string v2, "Exception-Type: "
    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {p2}, Ljava/lang/Object;->getClass()Ljava/lang/Class;
    move-result-object v2
    invoke-virtual {v2}, Ljava/lang/Class;->getName()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v2, "\n"
    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    if-eqz p1, :cond_no_th
    const-string v3, "Thread: "
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {p1}, Ljava/lang/Thread;->getName()Ljava/lang/String;
    move-result-object v3
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    :cond_no_th
    const-string v3, "Device: "
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget-object v3, Landroid/os/Build;->MANUFACTURER:Ljava/lang/String;
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, " "
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget-object v3, Landroid/os/Build;->MODEL:Ljava/lang/String;
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, " (Android "
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    sget-object v3, Landroid/os/Build$VERSION;->RELEASE:Ljava/lang/String;
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    const-string v3, ")\n\n"
    invoke-virtual {v0, v3}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;

    new-instance v2, Ljava/io/StringWriter;
    invoke-direct {v2}, Ljava/io/StringWriter;-><init>()V
    new-instance v3, Ljava/io/PrintWriter;
    invoke-direct {v3, v2}, Ljava/io/PrintWriter;-><init>(Ljava/io/Writer;)V
    invoke-virtual {p2, v3}, Ljava/lang/Throwable;->printStackTrace(Ljava/io/PrintWriter;)V
    invoke-virtual {v3}, Ljava/io/PrintWriter;->flush()V
    invoke-virtual {v2}, Ljava/io/StringWriter;->toString()Ljava/lang/String;
    move-result-object v2
    invoke-virtual {v0, v2}, Ljava/lang/StringBuilder;->append(Ljava/lang/String;)Ljava/lang/StringBuilder;
    invoke-virtual {v0}, Ljava/lang/StringBuilder;->toString()Ljava/lang/String;
    move-result-object v0

    const-string v2, "UTF-8"
    invoke-virtual {v0, v2}, Ljava/lang/String;->getBytes(Ljava/lang/String;)[B
    move-result-object v0
    new-instance v2, Ljava/io/FileOutputStream;
    const/4 v3, 0x0
    invoke-direct {v2, v1, v3}, Ljava/io/FileOutputStream;-><init>(Ljava/io/File;Z)V
    invoke-virtual {v2, v0}, Ljava/io/FileOutputStream;->write([B)V
    invoke-virtual {v2}, Ljava/io/FileOutputStream;->flush()V
    invoke-virtual {v2}, Ljava/io/FileOutputStream;->close()V
    :try_end_wr
    .catch Ljava/lang/Throwable; {:try_start_wr .. :try_end_wr} :catch_wr

    :catch_wr
    :cond_delegate
    iget-object v0, p0, Lcom/sfp/privateclient/SFPCrashReporter;->mPrevHandler:Ljava/lang/Thread$UncaughtExceptionHandler;
    if-eqz v0, :cond_done
    invoke-interface {v0, p1, p2}, Ljava/lang/Thread$UncaughtExceptionHandler;->uncaughtException(Ljava/lang/Thread;Ljava/lang/Throwable;)V

    :cond_done
    return-void
.end method
