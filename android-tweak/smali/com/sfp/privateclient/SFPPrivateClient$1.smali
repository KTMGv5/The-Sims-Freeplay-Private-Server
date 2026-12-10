.class Lcom/sfp/privateclient/SFPPrivateClient$1;
.super Ljava/lang/Object;
.implements Ljava/lang/Runnable;

.method constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public run()V
    .locals 3

    sget-boolean v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHeartbeatRunning:Z
    if-nez v0, :cond_tick
    return-void

    :cond_tick
    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->isLoggedIn()Z
    move-result v0
    if-eqz v0, :cond_resched
    const/4 v0, 0x4
    const/4 v1, 0x0
    invoke-static {v0, v1, v1, v1, v1}, Lcom/sfp/privateclient/SFPPrivateClient;->startAction(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Landroid/widget/TextView;)V

    :cond_resched
    sget-object v0, Lcom/sfp/privateclient/SFPPrivateClient;->sHandler:Landroid/os/Handler;
    const-wide/32 v1, 0xea60
    invoke-virtual {v0, p0, v1, v2}, Landroid/os/Handler;->postDelayed(Ljava/lang/Runnable;J)Z
    return-void
.end method
