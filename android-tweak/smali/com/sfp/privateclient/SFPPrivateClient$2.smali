.class Lcom/sfp/privateclient/SFPPrivateClient$2;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;

.method constructor <init>()V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 1

    invoke-static {}, Lcom/sfp/privateclient/SFPPrivateClient;->getActiveActivity()Landroid/app/Activity;
    move-result-object v0
    if-eqz v0, :cond_done
    invoke-static {v0}, Lcom/sfp/privateclient/SFPPrivateClient;->showControlPanel(Landroid/app/Activity;)V

    :cond_done
    return-void
.end method
