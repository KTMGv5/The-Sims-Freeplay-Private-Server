/*
 * SFPAtmospherePlugin.m — v119 Lighting, Shader & Colorblind Styler Plugin (iOS 8.0+ / armv7 / MRC).
 *
 * Provides 8 lighting/weather atmosphere presets inspired by v119 lightdata profiles
 * (Stock Crisp, Ultra Sharp HD, Golden Hour, Midnight Neon, Snow Day, Storm Night, Club Neon,
 * Sunset Glow), Colorblind Accessibility filter cycling, and Reload Shaders.
 */

#import <Foundation/Foundation.h>
#import <UIKit/UIKit.h>

#import "../SFPAddonAPI.h"
#import "../SFPTheme.h"

static NSString *const kSFPAtmoPresetKey = @"sfp_atmo_preset";
static NSString *const kSFPAtmoCBKey     = @"sfp_atmo_cb_mode";

static SFPAddonHost *SFPAtmoGetHost(void) {
    Class cls = NSClassFromString(@"SFPAddonHost");
    if (cls && [cls respondsToSelector:@selector(shared)]) {
        return (SFPAddonHost *)[cls performSelector:@selector(shared)];
    }
    return nil;
}

@interface SFPAtmospherePlugin : NSObject <SFPAddonPanelDelegate> {
@private
    BOOL _attached;
    SFPAddonHost *_host;
    UIView *_tintOverlay;
    UILabel *_statusLabel;
    NSMutableArray *_presetBtns;
    UIButton *_cbBtn;
}
+ (instancetype)shared;
- (void)attachIfReady:(SFPAddonHost *)candidate;
@end

@implementation SFPAtmospherePlugin

+ (instancetype)shared {
    static SFPAtmospherePlugin *inst = nil;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        inst = [[SFPAtmospherePlugin alloc] init];
    });
    return inst;
}

- (id)init {
    self = [super init];
    if (self) {
        _presetBtns = [[NSMutableArray alloc] init];
    }
    return self;
}

- (void)dealloc {
    [[NSNotificationCenter defaultCenter] removeObserver:self];
    [_tintOverlay removeFromSuperview];
    [_tintOverlay release]; _tintOverlay = nil;
    [_host release]; _host = nil;
    [_statusLabel release]; _statusLabel = nil;
    [_presetBtns release]; _presetBtns = nil;
    [_cbBtn release]; _cbBtn = nil;
    [super dealloc];
}

- (void)onCoreDidInit:(NSNotification *)note {
    SFPAddonHost *h = [note.object isKindOfClass:NSClassFromString(@"SFPAddonHost")] ? (SFPAddonHost *)note.object : nil;
    [self attachIfReady:h];
}

- (void)attachIfReady:(SFPAddonHost *)candidate {
    @synchronized (self) {
        if (_attached) return;
        SFPAddonHost *h = candidate ?: SFPAtmoGetHost();
        if (!h) return;
        _attached = YES;
        _host = [h retain];
    }
    [_host registerAddonPanelDelegate:self];

    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(4.5 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
        NSInteger p = [ud integerForKey:kSFPAtmoPresetKey];
        if (p > 0) [self applyPresetIndex:p silent:YES];
        NSInteger cb = [ud integerForKey:kSFPAtmoCBKey];
        if (cb > 0 && [(_host ?: SFPAtmoGetHost()) isEngineBridgeReady]) {
            [(_host ?: SFPAtmoGetHost()) setEngineVar:@"Core/Renderer/Colour Blindness" value:(double)cb];
        }
    });
    NSLog(@"[SFPAtmospherePlugin] Registered v%s with SFPAddonHost.", SFP_TWEAK_VERSION);
}

- (void)setOverlayTint:(UIColor *)color {
    SFPAddonHost *h = _host ?: SFPAtmoGetHost();
    dispatch_async(dispatch_get_main_queue(), ^{
        if (!color) {
            [_tintOverlay removeFromSuperview];
            [_tintOverlay release]; _tintOverlay = nil;
            return;
        }
        if (!_tintOverlay) {
            UIWindow *win = h ? [h mainWindow] : nil;
            CGRect f = win ? win.bounds : CGRectMake(0.0f, 0.0f, 1024.0f, 768.0f);
            _tintOverlay = [[UIView alloc] initWithFrame:f];
            _tintOverlay.userInteractionEnabled = NO;
            _tintOverlay.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
        }
        _tintOverlay.backgroundColor = color;
        if (h && ![_tintOverlay superview]) {
            [h attachHUDOverlaySubview:_tintOverlay];
        }
    });
}

+ (NSString *)nameForPreset:(NSInteger)preset {
    switch (preset) {
        case 1: return @"Ultra Sharp HD";
        case 2: return @"Golden Hour";
        case 3: return @"Midnight Neon";
        case 4: return @"Snow Day";
        case 5: return @"Storm Night";
        case 6: return @"Club Neon";
        case 7: return @"Sunset Glow";
        default: return @"Stock Crisp";
    }
}

- (void)applyPresetIndex:(NSInteger)preset silent:(BOOL)silent {
    if (preset < 0 || preset > 7) preset = 0;
    SFPAddonHost *h = _host ?: SFPAtmoGetHost();
    BOOL bridgeOk = (h && [h isEngineBridgeReady]);
    if (bridgeOk) {
        for (NSString *k in [NSArray arrayWithObjects:
                              @"Core/Renderer/Disable Fog",
                              @"Core/Renderer/LOD Bias Offset",
                              @"Shaders/Glass/Reflection Scale",
                              @"Shaders/Glass/Fresnel Bias",
                              @"Shaders/Car/Ambient",
                              @"Shaders/Car/Specular Bias",
                              @"Shaders/Car/Specular Power 1",
                              nil]) {
            [h resetEngineVar:k];
        }
    }

    if (preset == 1) {
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:1.0];
            [h setEngineVar:@"Core/Renderer/LOD Bias Offset" value:-0.6];
            [h setEngineVar:@"Shaders/Glass/Reflection Scale" value:12.0];
            [h setEngineVar:@"Shaders/Car/Specular Bias" value:0.65];
        }
        [self setOverlayTint:nil];
    } else if (preset == 2) {
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:0.0];
            [h setEngineVar:@"Shaders/Car/Ambient" value:1.55];
            [h setEngineVar:@"Shaders/Glass/Fresnel Bias" value:0.80];
            [h setEngineVar:@"Shaders/Car/Specular Bias" value:0.55];
        }
        [self setOverlayTint:[UIColor colorWithRed:1.0f green:0.58f blue:0.18f alpha:0.11f]];
    } else if (preset == 3) {
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:1.0];
            [h setEngineVar:@"Shaders/Car/Specular Power 1" value:16.0];
            [h setEngineVar:@"Shaders/Glass/Reflection Scale" value:16.0];
            [h setEngineVar:@"Shaders/Glass/Fresnel Bias" value:0.85];
        }
        [self setOverlayTint:[UIColor colorWithRed:0.10f green:0.35f blue:0.95f alpha:0.14f]];
    } else if (preset == 4) {
        // v119 Snow Day profile
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:0.0];
            [h setEngineVar:@"Shaders/Car/Ambient" value:1.65];
            [h setEngineVar:@"Shaders/Glass/Reflection Scale" value:10.0];
        }
        [self setOverlayTint:[UIColor colorWithRed:0.74f green:0.90f blue:1.0f alpha:0.10f]];
    } else if (preset == 5) {
        // v119 Storm Night profile
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:0.0];
            [h setEngineVar:@"Shaders/Car/Ambient" value:0.72];
            [h setEngineVar:@"Shaders/Glass/Fresnel Bias" value:0.90];
        }
        [self setOverlayTint:[UIColor colorWithRed:0.06f green:0.14f blue:0.36f alpha:0.20f]];
    } else if (preset == 6) {
        // v119 Club Neon profile
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:1.0];
            [h setEngineVar:@"Shaders/Car/Specular Power 1" value:20.0];
            [h setEngineVar:@"Shaders/Glass/Reflection Scale" value:18.0];
        }
        [self setOverlayTint:[UIColor colorWithRed:0.58f green:0.12f blue:0.88f alpha:0.13f]];
    } else if (preset == 7) {
        // v119 Sunset Glow profile
        if (bridgeOk) {
            [h setEngineVar:@"Core/Renderer/Disable Fog" value:0.0];
            [h setEngineVar:@"Shaders/Car/Ambient" value:1.40];
            [h setEngineVar:@"Shaders/Car/Specular Bias" value:0.70];
        }
        [self setOverlayTint:[UIColor colorWithRed:0.96f green:0.38f blue:0.24f alpha:0.13f]];
    } else {
        [self setOverlayTint:nil];
    }

    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    [ud setInteger:preset forKey:kSFPAtmoPresetKey];
    [ud synchronize];
    [self refreshAddonUI];
    if (!silent && h) {
        [h showToastOrAlertTitle:@"Atmosphere"
                         message:[NSString stringWithFormat:@"%@ atmosphere active", [SFPAtmospherePlugin nameForPreset:preset]]];
    }
}

#pragma mark - SFPAddonPanelDelegate

- (NSString *)addonDisplayName { return @"Atmosphere"; }
- (NSString *)sfpPluginIdentifier { return @"com.sfp.plugin.atmosphere"; }
- (NSString *)sfpPluginDisplayName { return @"Atmosphere & Shader Styler"; }
- (NSString *)sfpPluginVersion { return @SFP_TWEAK_VERSION; }
- (NSString *)sfpPluginMinRole { return @"player"; }
- (NSString *)sfpPluginDescription { return @"8 v119-inspired lighting presets (Snow Day, Storm Night, Club, Sunset, Sharp HD, Neon) + colorblind filters."; }
- (NSString *)addonStatusLine {
    NSInteger p = [[NSUserDefaults standardUserDefaults] integerForKey:kSFPAtmoPresetKey];
    return [SFPAtmospherePlugin nameForPreset:p];
}

- (CGFloat)buildAddonUIInContainer:(UIView *)card startY:(CGFloat)startY width:(CGFloat)w controller:(UIViewController *)controller {
    (void)controller;
    CGFloat pad = 16.0f;
    CGFloat innerW = w - pad * 2.0f;
    CGFloat btnW = (innerW - 32.0f) * 0.5f;
    CGFloat y = startY + 4.0f;

    [card addSubview:SFPMaterialMakeEyebrow(@"ATMOSPHERE & V119 LIGHTING PRESETS",
                                            CGRectMake(pad + 2.0f, y, innerW - 4.0f, 15.0f),
                                            SFP_M3_ON_SURFACE_VAR_HEX)];
    y += 19.0f;

    UIView *box = SFPMaterialMakeCard(CGRectMake(pad, y, innerW, 266.0f), SFP_M3_CONTAINER_HEX, SFP_M3_RADIUS_CARD, 0.08f);
    [_statusLabel release];
    _statusLabel = [[UILabel alloc] initWithFrame:CGRectMake(12.0f, 8.0f, innerW - 24.0f, 20.0f)];
    _statusLabel.backgroundColor = [UIColor clearColor];
    _statusLabel.textColor = SFPColorFromHex(SFP_M3_ON_SURFACE_HEX, 1.0f);
    _statusLabel.font = [UIFont boldSystemFontOfSize:12.0f];
    _statusLabel.adjustsFontSizeToFitWidth = YES;
    [box addSubview:_statusLabel];

    [_presetBtns removeAllObjects];
    for (NSInteger idx = 0; idx < 8; idx++) {
        NSInteger row = idx / 2;
        NSInteger col = idx % 2;
        CGFloat bx = (col == 0) ? 12.0f : (20.0f + btnW);
        CGFloat by = 34.0f + (CGFloat)row * 44.0f;
        UIButton *b = SFPMaterialMakeButton([SFPAtmospherePlugin nameForPreset:idx],
                                            CGRectMake(bx, by, btnW, 38.0f),
                                            SFPMaterialRoleNeutralTonal,
                                            SFP_M3_RADIUS_TILE,
                                            self,
                                            @selector(onPresetBtn:),
                                            idx);
        [_presetBtns addObject:b];
        [box addSubview:b];
    }

    [_cbBtn release];
    _cbBtn = [SFPMaterialMakeButton(@"Colorblind: Off", CGRectMake(12.0f, 214.0f, btnW, 38.0f), SFPMaterialRoleSecondaryTonal, SFP_M3_RADIUS_TILE, self, @selector(onCycleColorblind), 0) retain];
    [box addSubview:_cbBtn];
    [box addSubview:SFPMaterialMakeButton(@"Reload Shaders", CGRectMake(20.0f + btnW, 214.0f, btnW, 38.0f), SFPMaterialRoleVioletTonal, SFP_M3_RADIUS_TILE, self, @selector(onReloadShaders), 0)];

    [card addSubview:box];
    y += 274.0f;

    [self refreshAddonUI];
    return y;
}

- (void)refreshAddonUI {
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    NSInteger p = [ud integerForKey:kSFPAtmoPresetKey];
    if (p < 0 || p > 7) p = 0;
    NSInteger cb = [ud integerForKey:kSFPAtmoCBKey];
    NSString *cbName = (cb == 1) ? @"Protanopia" : ((cb == 2) ? @"Deuteranopia" : ((cb == 3) ? @"Tritanopia" : @"Off"));
    if (_statusLabel) {
        _statusLabel.text = [NSString stringWithFormat:@"Style: %@ · Accessibility: %@", [SFPAtmospherePlugin nameForPreset:p], cbName];
    }
    for (NSInteger i = 0; i < (NSInteger)[_presetBtns count]; i++) {
        UIButton *b = [_presetBtns objectAtIndex:(NSUInteger)i];
        SFPMaterialRole role = SFPMaterialRoleNeutralTonal;
        if (i == p) {
            role = (p == 2 || p == 7) ? SFPMaterialRoleTertiaryTonal
                 : ((p == 3 || p == 6) ? SFPMaterialRoleVioletTonal : SFPMaterialRolePrimaryTonal);
        }
        SFPMaterialStyleButton(b, role, SFP_M3_RADIUS_TILE);
    }
    if (_cbBtn) {
        [_cbBtn setTitle:[NSString stringWithFormat:@"Colorblind: %@", cbName] forState:UIControlStateNormal];
    }
}

- (void)onPresetBtn:(UIButton *)sender {
    [self applyPresetIndex:sender.tag silent:NO];
}

- (void)onCycleColorblind {
    SFPAddonHost *h = _host ?: SFPAtmoGetHost();
    NSUserDefaults *ud = [NSUserDefaults standardUserDefaults];
    NSInteger cur = [ud integerForKey:kSFPAtmoCBKey];
    NSInteger next = (cur + 1) % 4;
    if (h && [h isEngineBridgeReady]) {
        [h setEngineVar:@"Core/Renderer/Colour Blindness" value:(double)next];
    }
    [ud setInteger:next forKey:kSFPAtmoCBKey];
    [ud synchronize];
    [self refreshAddonUI];
}

- (void)onReloadShaders {
    SFPAddonHost *h = _host ?: SFPAtmoGetHost();
    if (!h || ![h isEngineBridgeReady]) {
        if (h) [h showToastOrAlertTitle:@"Addons Required" message:@"Install sfp-private-addons.deb first."];
        return;
    }
    [h triggerEngineAction:@"Core/Renderer/Reload Shaders"];
    [h showToastOrAlertTitle:@"Shaders" message:@"Engine shader reload queued cleanly."];
}

@end

__attribute__((constructor))
static void SFPAtmospherePluginInitialize(void) {
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    SFPAtmospherePlugin *inst = [SFPAtmospherePlugin shared];
    [[NSNotificationCenter defaultCenter] addObserver:inst
                                             selector:@selector(onCoreDidInit:)
                                                 name:kSFPPrivateCoreDidInitNotification
                                               object:nil];
    [inst attachIfReady:nil];
    [pool drain];
}
