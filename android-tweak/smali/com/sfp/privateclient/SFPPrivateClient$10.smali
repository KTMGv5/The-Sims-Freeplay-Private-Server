.class Lcom/sfp/privateclient/SFPPrivateClient$10;
.super Ljava/lang/Object;
.implements Landroid/view/View$OnClickListener;

.field final mDlg:Landroid/app/Dialog;

.method constructor <init>(Landroid/app/Dialog;)V
    .locals 0

    invoke-direct {p0}, Ljava/lang/Object;-><init>()V
    iput-object p1, p0, Lcom/sfp/privateclient/SFPPrivateClient$10;->mDlg:Landroid/app/Dialog;
    return-void
.end method

.method public onClick(Landroid/view/View;)V
    .locals 1

    iget-object v0, p0, Lcom/sfp/privateclient/SFPPrivateClient$10;->mDlg:Landroid/app/Dialog;
    if-eqz v0, :cond_done

    :try_start_0
    invoke-virtual {v0}, Landroid/app/Dialog;->dismiss()V
    :try_end_0
    .catch Ljava/lang/Throwable; {:try_start_0 .. :try_end_0} :catch_0

    :catch_0
    :cond_done
    return-void
.end method
