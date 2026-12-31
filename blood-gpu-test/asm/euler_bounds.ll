source_filename = "blood_nvptx"
target datalayout = "e-i64:64-i128:128-v16:16-v32:32-n16:32:64"
target triple = "nvptx64-nvidia-cuda"

%S_6cc74d4dbb9b9260f36229561d3d77b1 = type { i64, i64, i64, i64, i32, i8 }
%S_248d5a6a380bcbebd570bf109b32be90 = type { i64 }
%S_dd379ed40278de5b8fd360f7e597fec2 = type { i64, i64 }
%S_7a2dcc5e2ef8ab0f4b6230eac38b09d0 = type { i64, i64 }
%S_90ec923382abf9d7ff6275f412c42ca6 = type { i64, i8, i8 }
%S_1d69585155d9c7ae4788a927d3864d4c = type { [1 x i64] }
%S_2f52fb823dc94438117ebaa902fb5c04 = type { [4 x i64] }
%S_4ed3c8b4261684335e2b326af8b06f5f = type { i64, i64, i64, i64, i64, [0 x <64 x i8>] }
%S_00750a1c7fd05d326792d4df6d69ef5e = type { double, double, double, double, double }
%S_81035781f46b638c54fdd6770065787b = type { [64 x i64], [0 x <16 x i8>] }
%S_a56a350cb5819bdc26bf65fd48c89bef = type { i64, i64, i64, i64, i64, i64, i64, i64, i64, i64 }
%S_c06678bacd624234fa70fdce17d97ad6 = type { i32 }
%S_253ce0a411ab73c653a9f77f97d4f497 = type { [128 x i64], [0 x <64 x i8>] }
%S_3e05db4147c8f5b7ede4e3005c77282e = type { i64 }
%S_0c3468b336225f9de62bae2bb9533e5f = type { i64 }
%S_dd639469285944674a1bf4b7cde446fa = type { i64 }
%S_6fd571a3688b26a343a0a74b14daba62 = type { [12 x i64] }
%S_9eb514812b6795d203dbb26741963d52 = type { i32, i32, i64, i64, i64, i32, i32, i32, i16, i16 }
%S_2725a5dd77d314b9494037c401fa673b = type { i32, i32 }
%S_c5be99d1ac21b0967960d330a542b452 = type { i64, i64, i64, i64, i64, i64, i8, i8 }
%S_a8ab45527f642c00e908638d7228a3fe = type { [64 x i64] }
%S_d9a031d177486df4d0ffab771ef930fc = type { [4096 x i8] }
%S_6d8e569b81462da2aaac130180349a9f = type { [37 x i64] }
%S_0bb8e9578ec6b6f8d4459102cff5013b = type { [8 x i64] }
%E_e866839c39217537522df758ca3ca4c0 = type { i8, [1 x i64] }
%EV_e866839c39217537522df758ca3ca4c0_0 = type { {} }
%EV_e866839c39217537522df758ca3ca4c0_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_4a93c0f1b7182991d0d18482e2a85079 = type { i8, [1 x i64] }
%EV_4a93c0f1b7182991d0d18482e2a85079_0 = type { i8 }
%EV_4a93c0f1b7182991d0d18482e2a85079_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_0a4d793efd4b784c4ba30615701616ea = type { i8, [1 x i64] }
%EV_0a4d793efd4b784c4ba30615701616ea_0 = type { i64 }
%EV_0a4d793efd4b784c4ba30615701616ea_1 = type { %S_0c3468b336225f9de62bae2bb9533e5f }
%E_c6b627e87844fe80bc28dfc08847ff43 = type { i8, [1 x i64] }
%EV_c6b627e87844fe80bc28dfc08847ff43_1 = type { %S_248d5a6a380bcbebd570bf109b32be90 }
%E_12881578a29672e6ec7fb46dda7b5ef3 = type { i8, [1 x i64] }
%EV_12881578a29672e6ec7fb46dda7b5ef3_1 = type { i64 }
%E_cd93651080c364ddbced374b2d9e6078 = type { i8, [1 x i64] }
%EV_cd93651080c364ddbced374b2d9e6078_0 = type { i64 }
%EV_cd93651080c364ddbced374b2d9e6078_1 = type { i64 }
%E_e2bf7fa6fa880a9fcb83ac81d6ed0557 = type { i8, [2 x i64] }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_0 = type { i64 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_1 = type { i64, i8 }
%EV_e2bf7fa6fa880a9fcb83ac81d6ed0557_3 = type { i64 }
%E_905f21b803d33be644f975c77037307a = type { i8, [1 x i64] }
%EV_905f21b803d33be644f975c77037307a_0 = type { i64 }
declare { i64, i1 } @llvm.umul.with.overflow.i64(i64, i64) nounwind readnone
declare { i64, i1 } @llvm.uadd.with.overflow.i64(i64, i64) nounwind readnone
declare { i32, i1 } @llvm.uadd.with.overflow.i32(i32, i32) nounwind readnone
declare { i32, i1 } @llvm.usub.with.overflow.i32(i32, i32) nounwind readnone
declare double @llvm.sqrt.f64(double) nounwind readnone
declare void @llvm.lifetime.end.p0(i64 immarg, ptr nocapture)
declare void @llvm.lifetime.start.p0(i64 immarg, ptr nocapture)
declare void @llvm.trap() noreturn nounwind
declare void @llvm.memcpy.p0.p0.i64(ptr noalias nocapture writeonly, ptr noalias nocapture readonly, i64, i1 immarg) nounwind
declare i32 @llvm.nvvm.read.ptx.sreg.tid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.tid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.tid.z() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ntid.z() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.x() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.y() nounwind memory(none)
declare i32 @llvm.nvvm.read.ptx.sreg.ctaid.z() nounwind memory(none)
define internal fastcc i8 @blood$c6369fd019f6d43801f6f58bce7a0719(i64 noundef %arg_0, i64 noundef %arg_1, i64 noundef %arg_2, i32 noundef %arg_3, i32 noundef %arg_4, i32 noundef %arg_5, double noundef %arg_6, double noundef %arg_7, double noundef %arg_8) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_2 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_3 = alloca i32, align 4
  %slot_4 = alloca i32, align 4
  %slot_5 = alloca i32, align 4
  %slot_6 = alloca double, align 8
  %slot_7 = alloca double, align 8
  %slot_8 = alloca double, align 8
  %slot_9 = alloca i32, align 4
  %slot_10 = alloca i32, align 4
  %slot_11 = alloca i32, align 4
  %slot_12 = alloca i64, align 8
  %slot_13 = alloca i64, align 8
  %slot_14 = alloca i64, align 8
  %slot_15 = alloca i64, align 8
  %slot_16 = alloca i64, align 8
  %slot_17 = alloca i64, align 8
  %slot_18 = alloca i64, align 8
  %slot_19 = alloca i64, align 8
  %slot_20 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_21 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_22 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_23 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_24 = alloca i8, align 1
  %slot_25 = alloca {}, align 1
  %slot_26 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_27 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_28 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_29 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_30 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_31 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_32 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_33 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_34 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_35 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_36 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_37 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_38 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_39 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_40 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_41 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_42 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_43 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_44 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_45 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_46 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_47 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %areg_399 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_400 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_401 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_402 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_403 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_404 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_405 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_406 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_407 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_408 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_409 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_410 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_411 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_412 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_413 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_414 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_415 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_416 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_417 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_418 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_419 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i64 %arg_2, ptr %slot_2, align 8
  store i32 %arg_3, ptr %slot_3, align 4
  store i32 %arg_4, ptr %slot_4, align 4
  store i32 %arg_5, ptr %slot_5, align 4
  store double %arg_6, ptr %slot_6, align 8
  store double %arg_7, ptr %slot_7, align 8
  store double %arg_8, ptr %slot_8, align 8
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_9, align 4
  %gpu_ctaid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.y(), !range !5
  %gpu_ntid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.y(), !range !3
  %gpu_tid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.tid.y(), !range !4
  %gpu_gid_mul_1 = mul i32 %gpu_ctaid_y_1, %gpu_ntid_y_1
  %r_1 = add i32 %gpu_gid_mul_1, %gpu_tid_y_1
  store i32 %r_1, ptr %slot_10, align 4
  %gpu_ctaid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.z(), !range !5
  %gpu_ntid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.z(), !range !6
  %gpu_tid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.tid.z(), !range !7
  %gpu_gid_mul_2 = mul i32 %gpu_ctaid_z_2, %gpu_ntid_z_2
  %r_2 = add i32 %gpu_gid_mul_2, %gpu_tid_z_2
  store i32 %r_2, ptr %slot_11, align 4
  %r_3 = load i32, ptr %slot_9, align 4
  %r_4 = load i32, ptr %slot_3, align 4
  %r_5 = icmp uge i32 %r_3, %r_4
  br i1 %r_5, label %bb_3, label %bb_4
bb_1:
  br label %bb_12
bb_2:
  %bz8_3 = zext i1 true to i8
  store i8 %bz8_3, ptr %slot_24, align 1
  br label %bb_9
bb_3:
  br label %bb_2
bb_4:
  %r_6 = load i32, ptr %slot_10, align 4
  %r_7 = load i32, ptr %slot_4, align 4
  %r_8 = icmp uge i32 %r_6, %r_7
  br i1 %r_8, label %bb_5, label %bb_6
bb_5:
  br label %bb_2
bb_6:
  %r_9 = load i32, ptr %slot_11, align 4
  %r_10 = load i32, ptr %slot_5, align 4
  %r_11 = icmp uge i32 %r_9, %r_10
  br i1 %r_11, label %bb_7, label %bb_8
bb_7:
  br label %bb_2
bb_8:
  %bz8_4 = zext i1 false to i8
  store i8 %bz8_4, ptr %slot_24, align 1
  br label %bb_9
bb_9:
  %r_14.b8 = load i8, ptr %slot_24, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_14 = trunc i8 %r_14.b8 to i1
  br i1 %r_14, label %bb_10, label %bb_11
bb_10:
  ret i8 0
bb_11:
  br label %bb_1
bb_12:
  %r_18 = load i32, ptr %slot_3, align 4
  %r_19 = zext i32 %r_18 to i64
  store i64 %r_19, ptr %slot_12, align 8
  %r_20 = load i32, ptr %slot_4, align 4
  %r_21 = zext i32 %r_20 to i64
  %r_22 = load i64, ptr %slot_12, align 8
  %r_23 = mul nuw i64 %r_22, %r_21
  store i64 %r_23, ptr %slot_13, align 8
  %r_24 = load i32, ptr %slot_5, align 4
  %r_25 = zext i32 %r_24 to i64
  %r_26 = load i64, ptr %slot_13, align 8
  %ovp_5 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_26, i64 %r_25)
  %ovb_5 = extractvalue { i64, i1 } %ovp_5, 1
  br i1 %ovb_5, label %ov_trap_5, label %ov_ok_5, !prof !0
ov_trap_5:
  call void @llvm.trap()
  unreachable
ov_ok_5:
  %r_27 = extractvalue { i64, i1 } %ovp_5, 0
  store i64 %r_27, ptr %slot_14, align 8
  %r_28 = load i32, ptr %slot_9, align 4
  %r_29 = zext i32 %r_28 to i64
  store i64 %r_29, ptr %slot_15, align 8
  %r_30 = load i32, ptr %slot_10, align 4
  %r_31 = zext i32 %r_30 to i64
  %r_32 = load i64, ptr %slot_12, align 8
  %r_33 = mul nuw i64 %r_32, %r_31
  store i64 %r_33, ptr %slot_16, align 8
  %r_34 = load i32, ptr %slot_11, align 4
  %r_35 = zext i32 %r_34 to i64
  %r_36 = load i64, ptr %slot_13, align 8
  %r_37 = mul nuw i64 %r_36, %r_35
  store i64 %r_37, ptr %slot_17, align 8
  %r_38 = load i64, ptr %slot_15, align 8
  %r_39 = load i64, ptr %slot_16, align 8
  %r_40 = add nuw i64 %r_38, %r_39
  %r_41 = load i64, ptr %slot_17, align 8
  %r_42 = add nuw i64 %r_40, %r_41
  store i64 %r_42, ptr %slot_18, align 8
  %r_44 = load i64, ptr %slot_14, align 8
  %ovp_6 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 5, i64 %r_44)
  %ovb_6 = extractvalue { i64, i1 } %ovp_6, 1
  br i1 %ovb_6, label %ov_trap_6, label %ov_ok_6, !prof !0
ov_trap_6:
  call void @llvm.trap()
  unreachable
ov_ok_6:
  %r_45 = extractvalue { i64, i1 } %ovp_6, 0
  store i64 %r_45, ptr %slot_19, align 8
  %r_47 = load i64, ptr %slot_14, align 8
  %r_48 = load i64, ptr %slot_18, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_399, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_20)
  %cargp_7 = load i64, ptr %areg_399, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_20, i64 %cargp_7, i64 %r_47, i64 %r_48)
  %r_59 = load i64, ptr %slot_14, align 8
  %r_51 = load i32, ptr %slot_9, align 4
  %r_52 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_51, i32 2)
  %r_53 = zext i32 %r_52 to i64
  %r_54 = load i64, ptr %slot_16, align 8
  %r_55 = add nuw i64 %r_53, %r_54
  %r_56 = load i64, ptr %slot_17, align 8
  %r_57 = add nuw i64 %r_55, %r_56
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_400, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_26)
  %cargp_8 = load i64, ptr %areg_400, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_26, i64 %cargp_8, i64 %r_59, i64 %r_57)
  %r_70 = load i64, ptr %slot_14, align 8
  %r_62 = load i32, ptr %slot_9, align 4
  %r_63 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_62, i32 1)
  %r_64 = zext i32 %r_63 to i64
  %r_65 = load i64, ptr %slot_16, align 8
  %r_66 = add nuw i64 %r_64, %r_65
  %r_67 = load i64, ptr %slot_17, align 8
  %r_68 = add nuw i64 %r_66, %r_67
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_401, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_27)
  %cargp_9 = load i64, ptr %areg_401, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_27, i64 %cargp_9, i64 %r_70, i64 %r_68)
  %r_82 = load i64, ptr %slot_14, align 8
  %r_73 = load i32, ptr %slot_9, align 4
  %r_74 = load i32, ptr %slot_3, align 4
  %r_75 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_73, i32 1, i32 %r_74)
  %r_76 = zext i32 %r_75 to i64
  %r_77 = load i64, ptr %slot_16, align 8
  %r_78 = add nuw i64 %r_76, %r_77
  %r_79 = load i64, ptr %slot_17, align 8
  %r_80 = add nuw i64 %r_78, %r_79
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_402, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_28)
  %cargp_10 = load i64, ptr %areg_402, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_28, i64 %cargp_10, i64 %r_82, i64 %r_80)
  %r_94 = load i64, ptr %slot_14, align 8
  %r_85 = load i32, ptr %slot_9, align 4
  %r_86 = load i32, ptr %slot_3, align 4
  %r_87 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_85, i32 2, i32 %r_86)
  %r_88 = zext i32 %r_87 to i64
  %r_89 = load i64, ptr %slot_16, align 8
  %r_90 = add nuw i64 %r_88, %r_89
  %r_91 = load i64, ptr %slot_17, align 8
  %r_92 = add nuw i64 %r_90, %r_91
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_403, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_29)
  %cargp_11 = load i64, ptr %areg_403, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_29, i64 %cargp_11, i64 %r_94, i64 %r_92)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_21)
  call fastcc void @blood$117aafed37971c8f55b55cc42dda3819(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_21, ptr %slot_26, ptr %slot_27, ptr %slot_20, ptr %slot_28, ptr %slot_29)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_26)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_27)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_28)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_29)
  %r_109 = load i64, ptr %slot_14, align 8
  %r_99 = load i32, ptr %slot_10, align 4
  %r_100 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_99, i32 2)
  %r_101 = zext i32 %r_100 to i64
  %r_102 = load i64, ptr %slot_12, align 8
  %r_103 = mul nuw i64 %r_102, %r_101
  %r_104 = load i64, ptr %slot_15, align 8
  %r_105 = add nuw i64 %r_104, %r_103
  %r_106 = load i64, ptr %slot_17, align 8
  %ovp_12 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_105, i64 %r_106)
  %ovb_12 = extractvalue { i64, i1 } %ovp_12, 1
  br i1 %ovb_12, label %ov_trap_12, label %ov_ok_12, !prof !0
ov_trap_12:
  call void @llvm.trap()
  unreachable
ov_ok_12:
  %r_107 = extractvalue { i64, i1 } %ovp_12, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_404, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_30)
  %cargp_13 = load i64, ptr %areg_404, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_30, i64 %cargp_13, i64 %r_109, i64 %r_107)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_34)
  call fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_34, ptr %slot_30)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_30)
  %r_123 = load i64, ptr %slot_14, align 8
  %r_113 = load i32, ptr %slot_10, align 4
  %r_114 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_113, i32 1)
  %r_115 = zext i32 %r_114 to i64
  %r_116 = load i64, ptr %slot_12, align 8
  %r_117 = mul nuw i64 %r_116, %r_115
  %r_118 = load i64, ptr %slot_15, align 8
  %r_119 = add nuw i64 %r_118, %r_117
  %r_120 = load i64, ptr %slot_17, align 8
  %ovp_14 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_119, i64 %r_120)
  %ovb_14 = extractvalue { i64, i1 } %ovp_14, 1
  br i1 %ovb_14, label %ov_trap_14, label %ov_ok_14, !prof !0
ov_trap_14:
  call void @llvm.trap()
  unreachable
ov_ok_14:
  %r_121 = extractvalue { i64, i1 } %ovp_14, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_405, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_31)
  %cargp_15 = load i64, ptr %areg_405, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_31, i64 %cargp_15, i64 %r_123, i64 %r_121)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_35)
  call fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_35, ptr %slot_31)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_31)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_36)
  call fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_36, ptr %slot_20)
  %r_140 = load i64, ptr %slot_14, align 8
  %r_129 = load i32, ptr %slot_10, align 4
  %r_130 = load i32, ptr %slot_4, align 4
  %r_131 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_129, i32 1, i32 %r_130)
  %r_132 = zext i32 %r_131 to i64
  %r_133 = load i64, ptr %slot_12, align 8
  %r_134 = mul nuw i64 %r_133, %r_132
  %r_135 = load i64, ptr %slot_15, align 8
  %r_136 = add nuw i64 %r_135, %r_134
  %r_137 = load i64, ptr %slot_17, align 8
  %ovp_16 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_136, i64 %r_137)
  %ovb_16 = extractvalue { i64, i1 } %ovp_16, 1
  br i1 %ovb_16, label %ov_trap_16, label %ov_ok_16, !prof !0
ov_trap_16:
  call void @llvm.trap()
  unreachable
ov_ok_16:
  %r_138 = extractvalue { i64, i1 } %ovp_16, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_406, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_32)
  %cargp_17 = load i64, ptr %areg_406, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_32, i64 %cargp_17, i64 %r_140, i64 %r_138)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_37)
  call fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_37, ptr %slot_32)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_32)
  %r_155 = load i64, ptr %slot_14, align 8
  %r_144 = load i32, ptr %slot_10, align 4
  %r_145 = load i32, ptr %slot_4, align 4
  %r_146 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_144, i32 2, i32 %r_145)
  %r_147 = zext i32 %r_146 to i64
  %r_148 = load i64, ptr %slot_12, align 8
  %r_149 = mul nuw i64 %r_148, %r_147
  %r_150 = load i64, ptr %slot_15, align 8
  %r_151 = add nuw i64 %r_150, %r_149
  %r_152 = load i64, ptr %slot_17, align 8
  %ovp_18 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_151, i64 %r_152)
  %ovb_18 = extractvalue { i64, i1 } %ovp_18, 1
  br i1 %ovb_18, label %ov_trap_18, label %ov_ok_18, !prof !0
ov_trap_18:
  call void @llvm.trap()
  unreachable
ov_ok_18:
  %r_153 = extractvalue { i64, i1 } %ovp_18, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_407, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_33)
  %cargp_19 = load i64, ptr %areg_407, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_33, i64 %cargp_19, i64 %r_155, i64 %r_153)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_38)
  call fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_38, ptr %slot_33)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_33)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_22)
  call fastcc void @blood$117aafed37971c8f55b55cc42dda3819(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_22, ptr %slot_34, ptr %slot_35, ptr %slot_36, ptr %slot_37, ptr %slot_38)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_34)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_35)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_36)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_37)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_38)
  %r_170 = load i64, ptr %slot_14, align 8
  %r_159 = load i64, ptr %slot_15, align 8
  %r_160 = load i64, ptr %slot_16, align 8
  %r_161 = add nuw i64 %r_159, %r_160
  %r_163 = load i32, ptr %slot_11, align 4
  %r_164 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_163, i32 2)
  %r_165 = zext i32 %r_164 to i64
  %r_166 = load i64, ptr %slot_13, align 8
  %ovp_20 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_166, i64 %r_165)
  %ovb_20 = extractvalue { i64, i1 } %ovp_20, 1
  br i1 %ovb_20, label %ov_trap_20, label %ov_ok_20, !prof !0
ov_trap_20:
  call void @llvm.trap()
  unreachable
ov_ok_20:
  %r_167 = extractvalue { i64, i1 } %ovp_20, 0
  %ovp_21 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_161, i64 %r_167)
  %ovb_21 = extractvalue { i64, i1 } %ovp_21, 1
  br i1 %ovb_21, label %ov_trap_21, label %ov_ok_21, !prof !0
ov_trap_21:
  call void @llvm.trap()
  unreachable
ov_ok_21:
  %r_168 = extractvalue { i64, i1 } %ovp_21, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_408, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_39)
  %cargp_22 = load i64, ptr %areg_408, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_39, i64 %cargp_22, i64 %r_170, i64 %r_168)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_43)
  call fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_43, ptr %slot_39)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_39)
  %r_184 = load i64, ptr %slot_14, align 8
  %r_173 = load i64, ptr %slot_15, align 8
  %r_174 = load i64, ptr %slot_16, align 8
  %r_175 = add nuw i64 %r_173, %r_174
  %r_177 = load i32, ptr %slot_11, align 4
  %r_178 = call fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 %r_177, i32 1)
  %r_179 = zext i32 %r_178 to i64
  %r_180 = load i64, ptr %slot_13, align 8
  %ovp_23 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_180, i64 %r_179)
  %ovb_23 = extractvalue { i64, i1 } %ovp_23, 1
  br i1 %ovb_23, label %ov_trap_23, label %ov_ok_23, !prof !0
ov_trap_23:
  call void @llvm.trap()
  unreachable
ov_ok_23:
  %r_181 = extractvalue { i64, i1 } %ovp_23, 0
  %ovp_24 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_175, i64 %r_181)
  %ovb_24 = extractvalue { i64, i1 } %ovp_24, 1
  br i1 %ovb_24, label %ov_trap_24, label %ov_ok_24, !prof !0
ov_trap_24:
  call void @llvm.trap()
  unreachable
ov_ok_24:
  %r_182 = extractvalue { i64, i1 } %ovp_24, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_409, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_40)
  %cargp_25 = load i64, ptr %areg_409, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_40, i64 %cargp_25, i64 %r_184, i64 %r_182)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_44)
  call fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_44, ptr %slot_40)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_40)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_45)
  call fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_45, ptr %slot_20)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_20)
  %r_201 = load i64, ptr %slot_14, align 8
  %r_189 = load i64, ptr %slot_15, align 8
  %r_190 = load i64, ptr %slot_16, align 8
  %r_191 = add nuw i64 %r_189, %r_190
  %r_193 = load i32, ptr %slot_11, align 4
  %r_194 = load i32, ptr %slot_5, align 4
  %r_195 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_193, i32 1, i32 %r_194)
  %r_196 = zext i32 %r_195 to i64
  %r_197 = load i64, ptr %slot_13, align 8
  %ovp_26 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_197, i64 %r_196)
  %ovb_26 = extractvalue { i64, i1 } %ovp_26, 1
  br i1 %ovb_26, label %ov_trap_26, label %ov_ok_26, !prof !0
ov_trap_26:
  call void @llvm.trap()
  unreachable
ov_ok_26:
  %r_198 = extractvalue { i64, i1 } %ovp_26, 0
  %ovp_27 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_191, i64 %r_198)
  %ovb_27 = extractvalue { i64, i1 } %ovp_27, 1
  br i1 %ovb_27, label %ov_trap_27, label %ov_ok_27, !prof !0
ov_trap_27:
  call void @llvm.trap()
  unreachable
ov_ok_27:
  %r_199 = extractvalue { i64, i1 } %ovp_27, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_410, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_41)
  %cargp_28 = load i64, ptr %areg_410, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_41, i64 %cargp_28, i64 %r_201, i64 %r_199)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_46)
  call fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_46, ptr %slot_41)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_41)
  %r_216 = load i64, ptr %slot_14, align 8
  %r_204 = load i64, ptr %slot_15, align 8
  %r_205 = load i64, ptr %slot_16, align 8
  %r_206 = add nuw i64 %r_204, %r_205
  %r_208 = load i32, ptr %slot_11, align 4
  %r_209 = load i32, ptr %slot_5, align 4
  %r_210 = call fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 %r_208, i32 2, i32 %r_209)
  %r_211 = zext i32 %r_210 to i64
  %r_212 = load i64, ptr %slot_13, align 8
  %ovp_29 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 %r_212, i64 %r_211)
  %ovb_29 = extractvalue { i64, i1 } %ovp_29, 1
  br i1 %ovb_29, label %ov_trap_29, label %ov_ok_29, !prof !0
ov_trap_29:
  call void @llvm.trap()
  unreachable
ov_ok_29:
  %r_213 = extractvalue { i64, i1 } %ovp_29, 0
  %ovp_30 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_206, i64 %r_213)
  %ovb_30 = extractvalue { i64, i1 } %ovp_30, 1
  br i1 %ovb_30, label %ov_trap_30, label %ov_ok_30, !prof !0
ov_trap_30:
  call void @llvm.trap()
  unreachable
ov_ok_30:
  %r_214 = extractvalue { i64, i1 } %ovp_30, 0
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_411, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_42)
  %cargp_31 = load i64, ptr %areg_411, align 8
  call fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_42, i64 %cargp_31, i64 %r_216, i64 %r_214)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_47)
  call fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_47, ptr %slot_42)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_42)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_23)
  call fastcc void @blood$117aafed37971c8f55b55cc42dda3819(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_23, ptr %slot_43, ptr %slot_44, ptr %slot_45, ptr %slot_46, ptr %slot_47)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_43)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_44)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_45)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_46)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_47)
  %r_220 = load i64, ptr %slot_2, align 8
  %r_222 = load i64, ptr %slot_18, align 8
  %r_223 = mul i64 %r_222, 8
  %r_224 = add i64 %r_220, %r_223
  %r_226 = load i64, ptr %slot_18, align 8
  %r_227 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_412, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_33 = load i64, ptr %areg_412, align 8
  %r_228 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_33, i64 %r_226, i64 %r_227)
  %r_229 = load double, ptr %slot_7, align 8
  %r_230 = fmul double %r_229, %r_228
  %r_232 = load i64, ptr %slot_18, align 8
  %r_233 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_413, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  %cargp_34 = load i64, ptr %areg_413, align 8
  %r_234 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_34, i64 %r_232, i64 %r_233)
  %r_235 = load double, ptr %slot_21, align 8
  %r_236 = load double, ptr %slot_22, align 8
  %r_237 = fadd double %r_235, %r_236
  %r_238 = load double, ptr %slot_23, align 8
  %r_239 = fadd double %r_237, %r_238
  %r_240 = load double, ptr %slot_6, align 8
  %r_241 = fmul double %r_240, %r_239
  %r_242 = fsub double %r_234, %r_241
  %r_243 = load double, ptr %slot_8, align 8
  %r_244 = fmul double %r_243, %r_242
  %r_245 = fadd double %r_230, %r_244
  %gpu_p_38 = inttoptr i64 %r_224 to ptr addrspace(1)
  store double %r_245, ptr addrspace(1) %gpu_p_38, align 8
  %r_247 = load i64, ptr %slot_2, align 8
  %r_248 = load i64, ptr %slot_14, align 8
  %r_249 = load i64, ptr %slot_18, align 8
  %r_250 = add nuw i64 %r_248, %r_249
  %r_252 = mul i64 %r_250, 8
  %r_253 = add i64 %r_247, %r_252
  %r_254 = load i64, ptr %slot_14, align 8
  %r_255 = load i64, ptr %slot_18, align 8
  %r_256 = add nuw i64 %r_254, %r_255
  %r_258 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_414, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_40 = load i64, ptr %areg_414, align 8
  %r_259 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_40, i64 %r_256, i64 %r_258)
  %r_260 = load double, ptr %slot_7, align 8
  %r_261 = fmul double %r_260, %r_259
  %r_262 = load i64, ptr %slot_14, align 8
  %r_263 = load i64, ptr %slot_18, align 8
  %r_264 = add nuw i64 %r_262, %r_263
  %r_266 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_415, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  %cargp_41 = load i64, ptr %areg_415, align 8
  %r_267 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_41, i64 %r_264, i64 %r_266)
  %gep_f_42 = getelementptr inbounds i8, ptr %slot_21, i64 8
  %r_268 = load double, ptr %gep_f_42, align 8
  %gep_f_43 = getelementptr inbounds i8, ptr %slot_22, i64 24
  %r_269 = load double, ptr %gep_f_43, align 8
  %r_270 = fadd double %r_268, %r_269
  %gep_f_44 = getelementptr inbounds i8, ptr %slot_23, i64 16
  %r_271 = load double, ptr %gep_f_44, align 8
  %r_272 = fadd double %r_270, %r_271
  %r_273 = load double, ptr %slot_6, align 8
  %r_274 = fmul double %r_273, %r_272
  %r_275 = fsub double %r_267, %r_274
  %r_276 = load double, ptr %slot_8, align 8
  %r_277 = fmul double %r_276, %r_275
  %r_278 = fadd double %r_261, %r_277
  %gpu_p_45 = inttoptr i64 %r_253 to ptr addrspace(1)
  store double %r_278, ptr addrspace(1) %gpu_p_45, align 8
  %r_280 = load i64, ptr %slot_2, align 8
  %r_282 = load i64, ptr %slot_14, align 8
  %r_283 = mul nuw i64 2, %r_282
  %r_284 = load i64, ptr %slot_18, align 8
  %r_285 = add nuw i64 %r_283, %r_284
  %r_287 = mul i64 %r_285, 8
  %r_288 = add i64 %r_280, %r_287
  %r_290 = load i64, ptr %slot_14, align 8
  %r_291 = mul nuw i64 2, %r_290
  %r_292 = load i64, ptr %slot_18, align 8
  %r_293 = add nuw i64 %r_291, %r_292
  %r_295 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_416, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_47 = load i64, ptr %areg_416, align 8
  %r_296 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_47, i64 %r_293, i64 %r_295)
  %r_297 = load double, ptr %slot_7, align 8
  %r_298 = fmul double %r_297, %r_296
  %r_300 = load i64, ptr %slot_14, align 8
  %r_301 = mul nuw i64 2, %r_300
  %r_302 = load i64, ptr %slot_18, align 8
  %r_303 = add nuw i64 %r_301, %r_302
  %r_305 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_417, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  %cargp_48 = load i64, ptr %areg_417, align 8
  %r_306 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_48, i64 %r_303, i64 %r_305)
  %gep_f_49 = getelementptr inbounds i8, ptr %slot_21, i64 16
  %r_307 = load double, ptr %gep_f_49, align 8
  %gep_f_50 = getelementptr inbounds i8, ptr %slot_22, i64 8
  %r_308 = load double, ptr %gep_f_50, align 8
  %r_309 = fadd double %r_307, %r_308
  %gep_f_51 = getelementptr inbounds i8, ptr %slot_23, i64 24
  %r_310 = load double, ptr %gep_f_51, align 8
  %r_311 = fadd double %r_309, %r_310
  %r_312 = load double, ptr %slot_6, align 8
  %r_313 = fmul double %r_312, %r_311
  %r_314 = fsub double %r_306, %r_313
  %r_315 = load double, ptr %slot_8, align 8
  %r_316 = fmul double %r_315, %r_314
  %r_317 = fadd double %r_298, %r_316
  %gpu_p_52 = inttoptr i64 %r_288 to ptr addrspace(1)
  store double %r_317, ptr addrspace(1) %gpu_p_52, align 8
  %r_319 = load i64, ptr %slot_2, align 8
  %r_321 = load i64, ptr %slot_14, align 8
  %r_322 = mul nuw i64 3, %r_321
  %r_323 = load i64, ptr %slot_18, align 8
  %r_324 = add nuw i64 %r_322, %r_323
  %r_326 = mul i64 %r_324, 8
  %r_327 = add i64 %r_319, %r_326
  %r_329 = load i64, ptr %slot_14, align 8
  %r_330 = mul nuw i64 3, %r_329
  %r_331 = load i64, ptr %slot_18, align 8
  %r_332 = add nuw i64 %r_330, %r_331
  %r_334 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_418, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_54 = load i64, ptr %areg_418, align 8
  %r_335 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_54, i64 %r_332, i64 %r_334)
  %r_336 = load double, ptr %slot_7, align 8
  %r_337 = fmul double %r_336, %r_335
  %r_339 = load i64, ptr %slot_14, align 8
  %r_340 = mul nuw i64 3, %r_339
  %r_341 = load i64, ptr %slot_18, align 8
  %r_342 = add nuw i64 %r_340, %r_341
  %r_344 = load i64, ptr %slot_19, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_419, ptr nonnull align 8 %slot_1, i64 8, i1 false)
  %cargp_55 = load i64, ptr %areg_419, align 8
  %r_345 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_55, i64 %r_342, i64 %r_344)
  %gep_f_56 = getelementptr inbounds i8, ptr %slot_21, i64 24
  %r_346 = load double, ptr %gep_f_56, align 8
  %gep_f_57 = getelementptr inbounds i8, ptr %slot_22, i64 16
  %r_347 = load double, ptr %gep_f_57, align 8
  %r_348 = fadd double %r_346, %r_347
  %gep_f_58 = getelementptr inbounds i8, ptr %slot_23, i64 8
  %r_349 = load double, ptr %gep_f_58, align 8
  %r_350 = fadd double %r_348, %r_349
  %r_351 = load double, ptr %slot_6, align 8
  %r_352 = fmul double %r_351, %r_350
  %r_353 = fsub double %r_345, %r_352
  %r_354 = load double, ptr %slot_8, align 8
  %r_355 = fmul double %r_354, %r_353
  %r_356 = fadd double %r_337, %r_355
  %gpu_p_59 = inttoptr i64 %r_327 to ptr addrspace(1)
  store double %r_356, ptr addrspace(1) %gpu_p_59, align 8
  %r_358 = load i64, ptr %slot_2, align 8
  %r_360 = load i64, ptr %slot_14, align 8
  %r_361 = mul nuw i64 4, %r_360
  %r_362 = load i64, ptr %slot_18, align 8
  %r_363 = add nuw i64 %r_361, %r_362
  %r_365 = mul i64 %r_363, 8
  %r_366 = add i64 %r_358, %r_365
  %r_368 = load i64, ptr %slot_14, align 8
  %r_369 = mul nuw i64 4, %r_368
  %r_370 = load i64, ptr %slot_18, align 8
  %r_371 = add nuw i64 %r_369, %r_370
  %r_373 = load i64, ptr %slot_19, align 8
  %cargp_61 = load i64, ptr %slot_0, align 8
  %r_374 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_61, i64 %r_371, i64 %r_373)
  %r_375 = load double, ptr %slot_7, align 8
  %r_376 = fmul double %r_375, %r_374
  %r_378 = load i64, ptr %slot_14, align 8
  %r_379 = mul nuw i64 4, %r_378
  %r_380 = load i64, ptr %slot_18, align 8
  %r_381 = add nuw i64 %r_379, %r_380
  %r_383 = load i64, ptr %slot_19, align 8
  %cargp_62 = load i64, ptr %slot_1, align 8
  %r_384 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_62, i64 %r_381, i64 %r_383)
  %gep_f_63 = getelementptr inbounds i8, ptr %slot_21, i64 32
  %r_385 = load double, ptr %gep_f_63, align 8
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_21)
  %gep_f_64 = getelementptr inbounds i8, ptr %slot_22, i64 32
  %r_386 = load double, ptr %gep_f_64, align 8
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_22)
  %r_387 = fadd double %r_385, %r_386
  %gep_f_65 = getelementptr inbounds i8, ptr %slot_23, i64 32
  %r_388 = load double, ptr %gep_f_65, align 8
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_23)
  %r_389 = fadd double %r_387, %r_388
  %r_390 = load double, ptr %slot_6, align 8
  %r_391 = fmul double %r_390, %r_389
  %r_392 = fsub double %r_384, %r_391
  %r_393 = load double, ptr %slot_8, align 8
  %r_394 = fmul double %r_393, %r_392
  %r_395 = fadd double %r_376, %r_394
  %gpu_p_66 = inttoptr i64 %r_366 to ptr addrspace(1)
  store double %r_395, ptr addrspace(1) %gpu_p_66, align 8
  ret i8 0
}
define internal fastcc i8 @blood$91875ac1c90e32b495ba22d886424951(i64 noundef %arg_0, i32 noundef %arg_1, i32 noundef %arg_2, i32 noundef %arg_3, i32 noundef %arg_4) alwaysinline #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca i32, align 4
  %slot_2 = alloca i32, align 4
  %slot_3 = alloca i32, align 4
  %slot_4 = alloca i32, align 4
  %slot_5 = alloca i32, align 4
  %slot_6 = alloca i32, align 4
  %slot_7 = alloca i32, align 4
  %slot_8 = alloca i64, align 8
  %slot_9 = alloca i64, align 8
  %slot_10 = alloca i64, align 8
  %slot_11 = alloca double, align 8
  %slot_12 = alloca double, align 8
  %slot_13 = alloca double, align 8
  %slot_14 = alloca double, align 8
  %slot_15 = alloca double, align 8
  %slot_16 = alloca double, align 8
  %slot_17 = alloca double, align 8
  %slot_18 = alloca double, align 8
  %slot_19 = alloca double, align 8
  %slot_20 = alloca double, align 8
  %slot_21 = alloca i8, align 1
  %slot_22 = alloca double, align 8
  %slot_23 = alloca i8, align 1
  %slot_24 = alloca {}, align 1
  %slot_25 = alloca {}, align 1
  %slot_26 = alloca i8, align 1
  %slot_27 = alloca i8, align 1
  %slot_28 = alloca i8, align 1
  %slot_29 = alloca double, align 8
  %slot_30 = alloca double, align 8
  store i64 %arg_0, ptr %slot_0, align 8
  store i32 %arg_1, ptr %slot_1, align 4
  store i32 %arg_2, ptr %slot_2, align 4
  store i32 %arg_3, ptr %slot_3, align 4
  store i32 %arg_4, ptr %slot_4, align 4
  br label %bb_0
bb_0:
  %gpu_ctaid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.x(), !range !2
  %gpu_ntid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.x(), !range !3
  %gpu_tid_x_0 = call i32 @llvm.nvvm.read.ptx.sreg.tid.x(), !range !4
  %gpu_gid_mul_0 = mul i32 %gpu_ctaid_x_0, %gpu_ntid_x_0
  %r_0 = add i32 %gpu_gid_mul_0, %gpu_tid_x_0
  store i32 %r_0, ptr %slot_5, align 4
  %gpu_ctaid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.y(), !range !5
  %gpu_ntid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.y(), !range !3
  %gpu_tid_y_1 = call i32 @llvm.nvvm.read.ptx.sreg.tid.y(), !range !4
  %gpu_gid_mul_1 = mul i32 %gpu_ctaid_y_1, %gpu_ntid_y_1
  %r_1 = add i32 %gpu_gid_mul_1, %gpu_tid_y_1
  store i32 %r_1, ptr %slot_6, align 4
  %gpu_ctaid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ctaid.z(), !range !5
  %gpu_ntid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.ntid.z(), !range !6
  %gpu_tid_z_2 = call i32 @llvm.nvvm.read.ptx.sreg.tid.z(), !range !7
  %gpu_gid_mul_2 = mul i32 %gpu_ctaid_z_2, %gpu_ntid_z_2
  %r_2 = add i32 %gpu_gid_mul_2, %gpu_tid_z_2
  store i32 %r_2, ptr %slot_7, align 4
  %r_3 = load i32, ptr %slot_5, align 4
  %r_4 = load i32, ptr %slot_1, align 4
  %r_5 = icmp uge i32 %r_3, %r_4
  br i1 %r_5, label %bb_3, label %bb_4
bb_1:
  br label %bb_12
bb_2:
  %bz8_3 = zext i1 true to i8
  store i8 %bz8_3, ptr %slot_23, align 1
  br label %bb_9
bb_3:
  br label %bb_2
bb_4:
  %r_6 = load i32, ptr %slot_6, align 4
  %r_7 = load i32, ptr %slot_2, align 4
  %r_8 = icmp uge i32 %r_6, %r_7
  br i1 %r_8, label %bb_5, label %bb_6
bb_5:
  br label %bb_2
bb_6:
  %r_9 = load i32, ptr %slot_7, align 4
  %r_10 = load i32, ptr %slot_3, align 4
  %r_11 = icmp uge i32 %r_9, %r_10
  br i1 %r_11, label %bb_7, label %bb_8
bb_7:
  br label %bb_2
bb_8:
  %bz8_4 = zext i1 false to i8
  store i8 %bz8_4, ptr %slot_23, align 1
  br label %bb_9
bb_9:
  %r_14.b8 = load i8, ptr %slot_23, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_14 = trunc i8 %r_14.b8 to i1
  br i1 %r_14, label %bb_10, label %bb_11
bb_10:
  ret i8 0
bb_11:
  br label %bb_1
bb_12:
  %r_18 = load i32, ptr %slot_1, align 4
  %r_19 = zext i32 %r_18 to i64
  store i64 %r_19, ptr %slot_8, align 8
  %r_20 = load i32, ptr %slot_2, align 4
  %r_21 = zext i32 %r_20 to i64
  %r_22 = load i64, ptr %slot_8, align 8
  %r_23 = mul nuw i64 %r_22, %r_21
  %r_24 = load i32, ptr %slot_3, align 4
  %r_25 = zext i32 %r_24 to i64
  %r_26 = mul i64 %r_23, %r_25
  store i64 %r_26, ptr %slot_9, align 8
  %r_27 = load i32, ptr %slot_5, align 4
  %r_28 = zext i32 %r_27 to i64
  %r_29 = load i32, ptr %slot_6, align 4
  %r_30 = zext i32 %r_29 to i64
  %r_31 = load i32, ptr %slot_2, align 4
  %r_32 = zext i32 %r_31 to i64
  %r_33 = load i32, ptr %slot_7, align 4
  %r_34 = zext i32 %r_33 to i64
  %r_35 = mul nuw i64 %r_32, %r_34
  %r_36 = add nuw i64 %r_30, %r_35
  %r_37 = load i64, ptr %slot_8, align 8
  %r_38 = mul i64 %r_37, %r_36
  %r_39 = add i64 %r_28, %r_38
  store i64 %r_39, ptr %slot_10, align 8
  %r_41 = load i32, ptr %slot_4, align 4
  %r_42 = icmp eq i32 %r_41, 4
  br i1 %r_42, label %bb_14, label %bb_15
bb_13:
  br label %bb_16
bb_14:
  %r_43 = load i32, ptr %slot_5, align 4
  %r_44 = uitofp i32 %r_43 to double
  %r_45 = bitcast i64 4602678819172646912 to double
  %r_46 = fadd double %r_44, %r_45
  %r_47 = load i32, ptr %slot_1, align 4
  %r_48 = uitofp i32 %r_47 to double
  %r_49 = fdiv double %r_46, %r_48
  store double %r_49, ptr %slot_11, align 8
  %r_50 = load i32, ptr %slot_6, align 4
  %r_51 = uitofp i32 %r_50 to double
  %r_52 = bitcast i64 4602678819172646912 to double
  %r_53 = fadd double %r_51, %r_52
  %r_54 = load i32, ptr %slot_2, align 4
  %r_55 = uitofp i32 %r_54 to double
  %r_56 = fdiv double %r_53, %r_55
  store double %r_56, ptr %slot_12, align 8
  %r_57 = load i32, ptr %slot_7, align 4
  %r_58 = uitofp i32 %r_57 to double
  %r_59 = bitcast i64 4602678819172646912 to double
  %r_60 = fadd double %r_58, %r_59
  %r_61 = load i32, ptr %slot_3, align 4
  %r_62 = uitofp i32 %r_61 to double
  %r_63 = fdiv double %r_60, %r_62
  store double %r_63, ptr %slot_13, align 8
  %r_64 = bitcast i64 4599075939470750515 to double
  %r_65 = load double, ptr %slot_11, align 8
  %r_66 = fmul double %r_64, %r_65
  %r_67 = bitcast i64 4607182418800017408 to double
  %r_68 = fadd double %r_67, %r_66
  %r_69 = bitcast i64 4596373779694328218 to double
  %r_70 = load double, ptr %slot_12, align 8
  %r_71 = fmul double %r_69, %r_70
  %r_72 = load double, ptr %slot_12, align 8
  %r_73 = fmul double %r_71, %r_72
  %r_74 = fadd double %r_68, %r_73
  %r_75 = bitcast i64 4591870180066957722 to double
  %r_76 = load double, ptr %slot_13, align 8
  %r_77 = fmul double %r_75, %r_76
  %r_78 = fadd double %r_74, %r_77
  store double %r_78, ptr %slot_14, align 8
  %r_79 = bitcast i64 4596373779694328218 to double
  %r_80 = load double, ptr %slot_11, align 8
  %r_81 = fmul double %r_79, %r_80
  %r_82 = load double, ptr %slot_12, align 8
  %r_83 = fmul double %r_81, %r_82
  %r_84 = bitcast i64 4591870180066957722 to double
  %r_85 = fadd double %r_84, %r_83
  %r_86 = bitcast i64 4591870180066957722 to double
  %r_87 = load double, ptr %slot_13, align 8
  %r_88 = fmul double %r_86, %r_87
  %r_89 = fadd double %r_85, %r_88
  store double %r_89, ptr %slot_15, align 8
  %r_90 = bitcast i64 4596373779694328218 to double
  %r_91 = load double, ptr %slot_13, align 8
  %r_92 = fmul double %r_90, %r_91
  %r_93 = bitcast i64 4591870180066957722 to double
  %r_94 = load double, ptr %slot_11, align 8
  %r_95 = fmul double %r_93, %r_94
  %r_96 = fsub double %r_92, %r_95
  %r_97 = bitcast i64 4591870180066957722 to double
  %r_98 = load double, ptr %slot_12, align 8
  %r_99 = fmul double %r_97, %r_98
  %r_100 = fsub double %r_96, %r_99
  store double %r_100, ptr %slot_16, align 8
  %r_101 = bitcast i64 4591870180066957722 to double
  %r_102 = load double, ptr %slot_12, align 8
  %r_103 = fmul double %r_101, %r_102
  %r_104 = bitcast i64 4591870180066957722 to double
  %r_105 = load double, ptr %slot_11, align 8
  %r_106 = fmul double %r_104, %r_105
  %r_107 = load double, ptr %slot_13, align 8
  %r_108 = fmul double %r_106, %r_107
  %r_109 = fadd double %r_103, %r_108
  store double %r_109, ptr %slot_17, align 8
  %r_110 = load i64, ptr %slot_0, align 8
  %r_112 = load i64, ptr %slot_10, align 8
  %r_113 = mul i64 %r_112, 8
  %r_114 = add i64 %r_110, %r_113
  %r_115 = load double, ptr %slot_14, align 8
  %gpu_p_6 = inttoptr i64 %r_114 to ptr addrspace(1)
  store double %r_115, ptr addrspace(1) %gpu_p_6, align 8
  %r_117 = load i64, ptr %slot_0, align 8
  %r_118 = load i64, ptr %slot_9, align 8
  %r_119 = load i64, ptr %slot_10, align 8
  %r_120 = add i64 %r_118, %r_119
  %r_122 = mul i64 %r_120, 8
  %r_123 = add i64 %r_117, %r_122
  %r_124 = load double, ptr %slot_14, align 8
  %r_125 = load double, ptr %slot_15, align 8
  %r_126 = fmul double %r_124, %r_125
  %gpu_p_8 = inttoptr i64 %r_123 to ptr addrspace(1)
  store double %r_126, ptr addrspace(1) %gpu_p_8, align 8
  %r_128 = load i64, ptr %slot_0, align 8
  %r_130 = load i64, ptr %slot_9, align 8
  %r_131 = mul i64 2, %r_130
  %r_132 = load i64, ptr %slot_10, align 8
  %r_133 = add i64 %r_131, %r_132
  %r_135 = mul i64 %r_133, 8
  %r_136 = add i64 %r_128, %r_135
  %r_137 = load double, ptr %slot_14, align 8
  %r_138 = load double, ptr %slot_16, align 8
  %r_139 = fmul double %r_137, %r_138
  %gpu_p_10 = inttoptr i64 %r_136 to ptr addrspace(1)
  store double %r_139, ptr addrspace(1) %gpu_p_10, align 8
  %r_141 = load i64, ptr %slot_0, align 8
  %r_143 = load i64, ptr %slot_9, align 8
  %r_144 = mul i64 3, %r_143
  %r_145 = load i64, ptr %slot_10, align 8
  %r_146 = add i64 %r_144, %r_145
  %r_148 = mul i64 %r_146, 8
  %r_149 = add i64 %r_141, %r_148
  %r_150 = load double, ptr %slot_14, align 8
  %r_151 = load double, ptr %slot_17, align 8
  %r_152 = fmul double %r_150, %r_151
  %gpu_p_12 = inttoptr i64 %r_149 to ptr addrspace(1)
  store double %r_152, ptr addrspace(1) %gpu_p_12, align 8
  %r_154 = load i64, ptr %slot_0, align 8
  %r_156 = load i64, ptr %slot_9, align 8
  %r_157 = mul i64 4, %r_156
  %r_158 = load i64, ptr %slot_10, align 8
  %r_159 = add i64 %r_157, %r_158
  %r_161 = mul i64 %r_159, 8
  %r_162 = add i64 %r_154, %r_161
  %r_163 = bitcast i64 4596373779694328218 to double
  %r_164 = load double, ptr %slot_11, align 8
  %r_165 = fmul double %r_163, %r_164
  %r_166 = bitcast i64 4607182418800017408 to double
  %r_167 = fadd double %r_166, %r_165
  %r_168 = bitcast i64 4591870180066957722 to double
  %r_169 = load double, ptr %slot_12, align 8
  %r_170 = fmul double %r_168, %r_169
  %r_171 = fadd double %r_167, %r_170
  %r_172 = bitcast i64 4599075939470750515 to double
  %r_173 = load double, ptr %slot_13, align 8
  %r_174 = fmul double %r_172, %r_173
  %r_175 = load double, ptr %slot_13, align 8
  %r_176 = fmul double %r_174, %r_175
  %r_177 = fadd double %r_171, %r_176
  %r_178 = bitcast i64 4612811918334230528 to double
  %r_179 = fmul double %r_177, %r_178
  %r_180 = bitcast i64 4602678819172646912 to double
  %r_181 = load double, ptr %slot_14, align 8
  %r_182 = fmul double %r_180, %r_181
  %r_183 = load double, ptr %slot_15, align 8
  %r_184 = load double, ptr %slot_15, align 8
  %r_185 = fmul double %r_183, %r_184
  %r_186 = load double, ptr %slot_16, align 8
  %r_187 = load double, ptr %slot_16, align 8
  %r_188 = fmul double %r_186, %r_187
  %r_189 = fadd double %r_185, %r_188
  %r_190 = load double, ptr %slot_17, align 8
  %r_191 = load double, ptr %slot_17, align 8
  %r_192 = fmul double %r_190, %r_191
  %r_193 = fadd double %r_189, %r_192
  %r_194 = fmul double %r_182, %r_193
  %r_195 = fadd double %r_179, %r_194
  %gpu_p_14 = inttoptr i64 %r_162 to ptr addrspace(1)
  store double %r_195, ptr addrspace(1) %gpu_p_14, align 8
  ret i8 0
bb_15:
  br label %bb_13
bb_16:
  %r_201 = load i32, ptr %slot_4, align 4
  %r_202 = icmp eq i32 %r_201, 0
  br i1 %r_202, label %bb_18, label %bb_19
bb_17:
  %r_209 = load i32, ptr %slot_4, align 4
  %r_210 = icmp eq i32 %r_209, 1
  br i1 %r_210, label %bb_21, label %bb_22
bb_18:
  %r_204 = load i32, ptr %slot_5, align 4
  %r_205 = mul i32 2, %r_204
  %r_206 = load i32, ptr %slot_1, align 4
  %r_207 = icmp ult i32 %r_205, %r_206
  %bz8_15 = zext i1 %r_207 to i8
  store i8 %bz8_15, ptr %slot_28, align 1
  br label %bb_28
bb_19:
  br label %bb_17
bb_20:
  %r_217 = load i32, ptr %slot_4, align 4
  %r_218 = icmp eq i32 %r_217, 2
  br i1 %r_218, label %bb_24, label %bb_25
bb_21:
  %r_212 = load i32, ptr %slot_6, align 4
  %r_213 = mul i32 2, %r_212
  %r_214 = load i32, ptr %slot_2, align 4
  %r_215 = icmp ult i32 %r_213, %r_214
  %bz8_16 = zext i1 %r_215 to i8
  store i8 %bz8_16, ptr %slot_27, align 1
  br label %bb_27
bb_22:
  br label %bb_20
bb_23:
  %r_224 = load i32, ptr %slot_5, align 4
  %r_225 = uitofp i32 %r_224 to double
  %r_226 = bitcast i64 4602678819172646912 to double
  %r_227 = fadd double %r_225, %r_226
  %r_228 = load i32, ptr %slot_1, align 4
  %r_229 = uitofp i32 %r_228 to double
  %r_230 = fdiv double %r_227, %r_229
  %r_231 = bitcast i64 4601778099247172813 to double
  %r_232 = fsub double %r_230, %r_231
  store double %r_232, ptr %slot_18, align 8
  %r_233 = load i32, ptr %slot_6, align 4
  %r_234 = uitofp i32 %r_233 to double
  %r_235 = bitcast i64 4602678819172646912 to double
  %r_236 = fadd double %r_234, %r_235
  %r_237 = load i32, ptr %slot_2, align 4
  %r_238 = uitofp i32 %r_237 to double
  %r_239 = fdiv double %r_236, %r_238
  %r_240 = bitcast i64 4602678819172646912 to double
  %r_241 = fsub double %r_239, %r_240
  store double %r_241, ptr %slot_19, align 8
  %r_242 = load i32, ptr %slot_7, align 4
  %r_243 = uitofp i32 %r_242 to double
  %r_244 = bitcast i64 4602678819172646912 to double
  %r_245 = fadd double %r_243, %r_244
  %r_246 = load i32, ptr %slot_3, align 4
  %r_247 = uitofp i32 %r_246 to double
  %r_248 = fdiv double %r_245, %r_247
  %r_249 = bitcast i64 4603129179135383962 to double
  %r_250 = fsub double %r_248, %r_249
  store double %r_250, ptr %slot_20, align 8
  %r_251 = load double, ptr %slot_18, align 8
  %r_252 = load double, ptr %slot_18, align 8
  %r_253 = fmul double %r_251, %r_252
  %r_254 = load double, ptr %slot_19, align 8
  %r_255 = load double, ptr %slot_19, align 8
  %r_256 = fmul double %r_254, %r_255
  %r_257 = fadd double %r_253, %r_256
  %r_258 = load double, ptr %slot_20, align 8
  %r_259 = load double, ptr %slot_20, align 8
  %r_260 = fmul double %r_258, %r_259
  %r_261 = fadd double %r_257, %r_260
  %r_262 = bitcast i64 4585925428558828667 to double
  %r_263 = fcmp olt double %r_261, %r_262
  %bz8_17 = zext i1 %r_263 to i8
  store i8 %bz8_17, ptr %slot_26, align 1
  br label %bb_26
bb_24:
  %r_220 = load i32, ptr %slot_7, align 4
  %r_221 = mul i32 2, %r_220
  %r_222 = load i32, ptr %slot_3, align 4
  %r_223 = icmp ult i32 %r_221, %r_222
  %bz8_18 = zext i1 %r_223 to i8
  store i8 %bz8_18, ptr %slot_26, align 1
  br label %bb_26
bb_25:
  br label %bb_23
bb_26:
  %r_264.b8 = load i8, ptr %slot_26, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_264 = trunc i8 %r_264.b8 to i1
  %bz8_19 = zext i1 %r_264 to i8
  store i8 %bz8_19, ptr %slot_27, align 1
  br label %bb_27
bb_27:
  %r_265.b8 = load i8, ptr %slot_27, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_265 = trunc i8 %r_265.b8 to i1
  %bz8_20 = zext i1 %r_265 to i8
  store i8 %bz8_20, ptr %slot_28, align 1
  br label %bb_28
bb_28:
  %r_266.b8 = load i8, ptr %slot_28, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_266 = trunc i8 %r_266.b8 to i1
  %bz8_21 = zext i1 %r_266 to i8
  store i8 %bz8_21, ptr %slot_21, align 1
  %r_267.b8 = load i8, ptr %slot_21, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_267 = trunc i8 %r_267.b8 to i1
  br i1 %r_267, label %bb_30, label %bb_31
bb_29:
  %r_269 = bitcast i64 4591870180066957722 to double
  store double %r_269, ptr %slot_29, align 8
  br label %bb_32
bb_30:
  %r_268 = bitcast i64 4607182418800017408 to double
  store double %r_268, ptr %slot_29, align 8
  br label %bb_32
bb_31:
  br label %bb_29
bb_32:
  %r_270 = load double, ptr %slot_29, align 8
  store double %r_270, ptr %slot_22, align 8
  %r_271 = load i64, ptr %slot_0, align 8
  %r_273 = load i64, ptr %slot_10, align 8
  %r_274 = mul i64 %r_273, 8
  %r_275 = add i64 %r_271, %r_274
  %r_276.b8 = load i8, ptr %slot_21, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_276 = trunc i8 %r_276.b8 to i1
  br i1 %r_276, label %bb_34, label %bb_35
bb_33:
  %r_278 = bitcast i64 4593671619917905920 to double
  store double %r_278, ptr %slot_30, align 8
  br label %bb_36
bb_34:
  %r_277 = bitcast i64 4607182418800017408 to double
  store double %r_277, ptr %slot_30, align 8
  br label %bb_36
bb_35:
  br label %bb_33
bb_36:
  %r_279 = load double, ptr %slot_30, align 8
  %gpu_p_23 = inttoptr i64 %r_275 to ptr addrspace(1)
  store double %r_279, ptr addrspace(1) %gpu_p_23, align 8
  %r_281 = load i64, ptr %slot_0, align 8
  %r_282 = load i64, ptr %slot_9, align 8
  %r_283 = load i64, ptr %slot_10, align 8
  %r_284 = add i64 %r_282, %r_283
  %r_286 = mul i64 %r_284, 8
  %r_287 = add i64 %r_281, %r_286
  %r_288 = bitcast i64 0 to double
  %gpu_p_25 = inttoptr i64 %r_287 to ptr addrspace(1)
  store double %r_288, ptr addrspace(1) %gpu_p_25, align 8
  %r_290 = load i64, ptr %slot_0, align 8
  %r_292 = load i64, ptr %slot_9, align 8
  %r_293 = mul i64 2, %r_292
  %r_294 = load i64, ptr %slot_10, align 8
  %r_295 = add i64 %r_293, %r_294
  %r_297 = mul i64 %r_295, 8
  %r_298 = add i64 %r_290, %r_297
  %r_299 = bitcast i64 0 to double
  %gpu_p_27 = inttoptr i64 %r_298 to ptr addrspace(1)
  store double %r_299, ptr addrspace(1) %gpu_p_27, align 8
  %r_301 = load i64, ptr %slot_0, align 8
  %r_303 = load i64, ptr %slot_9, align 8
  %r_304 = mul i64 3, %r_303
  %r_305 = load i64, ptr %slot_10, align 8
  %r_306 = add i64 %r_304, %r_305
  %r_308 = mul i64 %r_306, 8
  %r_309 = add i64 %r_301, %r_308
  %r_310 = bitcast i64 0 to double
  %gpu_p_29 = inttoptr i64 %r_309 to ptr addrspace(1)
  store double %r_310, ptr addrspace(1) %gpu_p_29, align 8
  %r_312 = load i64, ptr %slot_0, align 8
  %r_314 = load i64, ptr %slot_9, align 8
  %r_315 = mul i64 4, %r_314
  %r_316 = load i64, ptr %slot_10, align 8
  %r_317 = add i64 %r_315, %r_316
  %r_319 = mul i64 %r_317, 8
  %r_320 = add i64 %r_312, %r_319
  %r_321 = bitcast i64 4612811918334230528 to double
  %r_322 = load double, ptr %slot_22, align 8
  %r_323 = fmul double %r_322, %r_321
  %gpu_p_31 = inttoptr i64 %r_320 to ptr addrspace(1)
  store double %r_323, ptr addrspace(1) %gpu_p_31, align 8
  ret i8 0
}
define internal fastcc void @blood$512d63edd3321b01c5bac1151e9bfb1d(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, i64 noundef %arg_0, i64 noundef %arg_1, i64 noundef %arg_2) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca i64, align 8
  %slot_2 = alloca i64, align 8
  %slot_3 = alloca i64, align 8
  %slot_4 = alloca double, align 8
  %slot_5 = alloca double, align 8
  %slot_6 = alloca double, align 8
  %slot_7 = alloca double, align 8
  %slot_8 = alloca double, align 8
  %slot_9 = alloca double, align 8
  %slot_10 = alloca double, align 8
  %slot_11 = alloca double, align 8
  %slot_12 = alloca double, align 8
  %areg_71 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_72 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_73 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %areg_74 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i64 %arg_2, ptr %slot_2, align 8
  br label %bb_0
bb_0:
  %r_1 = load i64, ptr %slot_1, align 8
  %ovp_0 = call { i64, i1 } @llvm.umul.with.overflow.i64(i64 5, i64 %r_1)
  %ovb_0 = extractvalue { i64, i1 } %ovp_0, 1
  br i1 %ovb_0, label %ov_trap_0, label %ov_ok_0, !prof !0
ov_trap_0:
  call void @llvm.trap()
  unreachable
ov_ok_0:
  %r_2 = extractvalue { i64, i1 } %ovp_0, 0
  store i64 %r_2, ptr %slot_3, align 8
  %r_4 = load i64, ptr %slot_2, align 8
  %r_5 = load i64, ptr %slot_3, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_71, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_1 = load i64, ptr %areg_71, align 8
  %r_6 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_1, i64 %r_4, i64 %r_5)
  store double %r_6, ptr %slot_4, align 8
  %r_7 = load i64, ptr %slot_1, align 8
  %r_8 = load i64, ptr %slot_2, align 8
  %ovp_2 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_7, i64 %r_8)
  %ovb_2 = extractvalue { i64, i1 } %ovp_2, 1
  br i1 %ovb_2, label %ov_trap_2, label %ov_ok_2, !prof !0
ov_trap_2:
  call void @llvm.trap()
  unreachable
ov_ok_2:
  %r_9 = extractvalue { i64, i1 } %ovp_2, 0
  %r_11 = load i64, ptr %slot_3, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_72, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_3 = load i64, ptr %areg_72, align 8
  %r_12 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_3, i64 %r_9, i64 %r_11)
  store double %r_12, ptr %slot_5, align 8
  %r_14 = load i64, ptr %slot_1, align 8
  %r_15 = mul nuw i64 2, %r_14
  %r_16 = load i64, ptr %slot_2, align 8
  %ovp_4 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_15, i64 %r_16)
  %ovb_4 = extractvalue { i64, i1 } %ovp_4, 1
  br i1 %ovb_4, label %ov_trap_4, label %ov_ok_4, !prof !0
ov_trap_4:
  call void @llvm.trap()
  unreachable
ov_ok_4:
  %r_17 = extractvalue { i64, i1 } %ovp_4, 0
  %r_19 = load i64, ptr %slot_3, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_73, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_5 = load i64, ptr %areg_73, align 8
  %r_20 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_5, i64 %r_17, i64 %r_19)
  store double %r_20, ptr %slot_6, align 8
  %r_22 = load i64, ptr %slot_1, align 8
  %r_23 = mul nuw i64 3, %r_22
  %r_24 = load i64, ptr %slot_2, align 8
  %ovp_6 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_23, i64 %r_24)
  %ovb_6 = extractvalue { i64, i1 } %ovp_6, 1
  br i1 %ovb_6, label %ov_trap_6, label %ov_ok_6, !prof !0
ov_trap_6:
  call void @llvm.trap()
  unreachable
ov_ok_6:
  %r_25 = extractvalue { i64, i1 } %ovp_6, 0
  %r_27 = load i64, ptr %slot_3, align 8
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %areg_74, ptr nonnull align 8 %slot_0, i64 8, i1 false)
  %cargp_7 = load i64, ptr %areg_74, align 8
  %r_28 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_7, i64 %r_25, i64 %r_27)
  store double %r_28, ptr %slot_7, align 8
  %r_30 = load i64, ptr %slot_1, align 8
  %r_31 = mul nuw i64 4, %r_30
  %r_32 = load i64, ptr %slot_2, align 8
  %ovp_8 = call { i64, i1 } @llvm.uadd.with.overflow.i64(i64 %r_31, i64 %r_32)
  %ovb_8 = extractvalue { i64, i1 } %ovp_8, 1
  br i1 %ovb_8, label %ov_trap_8, label %ov_ok_8, !prof !0
ov_trap_8:
  call void @llvm.trap()
  unreachable
ov_ok_8:
  %r_33 = extractvalue { i64, i1 } %ovp_8, 0
  %r_35 = load i64, ptr %slot_3, align 8
  %cargp_9 = load i64, ptr %slot_0, align 8
  %r_36 = call fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 %cargp_9, i64 %r_33, i64 %r_35)
  store double %r_36, ptr %slot_8, align 8
  %r_37 = bitcast i64 4607182418800017408 to double
  %r_38 = load double, ptr %slot_4, align 8
  %r_39 = fdiv double %r_37, %r_38
  store double %r_39, ptr %slot_9, align 8
  %r_40 = load double, ptr %slot_5, align 8
  %r_41 = load double, ptr %slot_9, align 8
  %r_42 = fmul double %r_40, %r_41
  store double %r_42, ptr %slot_10, align 8
  %r_43 = load double, ptr %slot_6, align 8
  %r_44 = load double, ptr %slot_9, align 8
  %r_45 = fmul double %r_43, %r_44
  store double %r_45, ptr %slot_11, align 8
  %r_46 = load double, ptr %slot_7, align 8
  %r_47 = load double, ptr %slot_9, align 8
  %r_48 = fmul double %r_46, %r_47
  store double %r_48, ptr %slot_12, align 8
  %r_49 = load double, ptr %slot_5, align 8
  %r_50 = load double, ptr %slot_10, align 8
  %r_51 = fmul double %r_49, %r_50
  %r_52 = load double, ptr %slot_6, align 8
  %r_53 = load double, ptr %slot_11, align 8
  %r_54 = fmul double %r_52, %r_53
  %r_55 = fadd double %r_51, %r_54
  %r_56 = load double, ptr %slot_7, align 8
  %r_57 = load double, ptr %slot_12, align 8
  %r_58 = fmul double %r_56, %r_57
  %r_59 = fadd double %r_55, %r_58
  %r_60 = bitcast i64 4602678819172646912 to double
  %r_61 = fmul double %r_60, %r_59
  %r_62 = load double, ptr %slot_8, align 8
  %r_63 = fsub double %r_62, %r_61
  %r_64 = bitcast i64 4600877379321698714 to double
  %r_65 = fmul double %r_64, %r_63
  %r_66 = load double, ptr %slot_4, align 8
  %r_67 = load double, ptr %slot_10, align 8
  %r_68 = load double, ptr %slot_11, align 8
  %r_69 = load double, ptr %slot_12, align 8
  store double %r_66, ptr %__sret, align 8
  %msf_11 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_67, ptr %msf_11, align 8
  %msf_12 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_68, ptr %msf_12, align 8
  %msf_13 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_69, ptr %msf_13, align 8
  %msf_14 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_65, ptr %msf_14, align 8
  ret void
}
define internal fastcc i32 @blood$0d75bf2ed3445b889ee026fd721786ba(i32 noundef %arg_0, i32 noundef %arg_1) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca i32, align 4
  %slot_1 = alloca i32, align 4
  %slot_2 = alloca i32, align 4
  store i32 %arg_0, ptr %slot_0, align 4
  store i32 %arg_1, ptr %slot_1, align 4
  br label %bb_0
bb_0:
  %r_0 = load i32, ptr %slot_0, align 4
  %r_1 = load i32, ptr %slot_1, align 4
  %r_2 = icmp uge i32 %r_0, %r_1
  br i1 %r_2, label %bb_2, label %bb_3
bb_1:
  store i32 0, ptr %slot_2, align 4
  br label %bb_4
bb_2:
  %r_3 = load i32, ptr %slot_0, align 4
  %r_4 = load i32, ptr %slot_1, align 4
  %r_5 = sub nuw i32 %r_3, %r_4
  store i32 %r_5, ptr %slot_2, align 4
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_7 = load i32, ptr %slot_2, align 4
  ret i32 %r_7
}
define internal fastcc i32 @blood$48453c3314d4bf6f069b9788f2e85c15(i32 noundef %arg_0, i32 noundef %arg_1, i32 noundef %arg_2) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca i32, align 4
  %slot_1 = alloca i32, align 4
  %slot_2 = alloca i32, align 4
  %slot_3 = alloca i32, align 4
  store i32 %arg_0, ptr %slot_0, align 4
  store i32 %arg_1, ptr %slot_1, align 4
  store i32 %arg_2, ptr %slot_2, align 4
  br label %bb_0
bb_0:
  %r_0 = load i32, ptr %slot_0, align 4
  %r_1 = load i32, ptr %slot_1, align 4
  %ovp_0 = call { i32, i1 } @llvm.uadd.with.overflow.i32(i32 %r_0, i32 %r_1)
  %ovb_0 = extractvalue { i32, i1 } %ovp_0, 1
  br i1 %ovb_0, label %ov_trap_0, label %ov_ok_0, !prof !0
ov_trap_0:
  call void @llvm.trap()
  unreachable
ov_ok_0:
  %r_2 = extractvalue { i32, i1 } %ovp_0, 0
  %r_3 = load i32, ptr %slot_2, align 4
  %r_4 = icmp ult i32 %r_2, %r_3
  br i1 %r_4, label %bb_2, label %bb_3
bb_1:
  %r_9 = load i32, ptr %slot_2, align 4
  %ovp_1 = call { i32, i1 } @llvm.usub.with.overflow.i32(i32 %r_9, i32 1)
  %ovb_1 = extractvalue { i32, i1 } %ovp_1, 1
  br i1 %ovb_1, label %ov_trap_1, label %ov_ok_1, !prof !0
ov_trap_1:
  call void @llvm.trap()
  unreachable
ov_ok_1:
  %r_10 = extractvalue { i32, i1 } %ovp_1, 0
  store i32 %r_10, ptr %slot_3, align 4
  br label %bb_4
bb_2:
  %r_5 = load i32, ptr %slot_0, align 4
  %r_6 = load i32, ptr %slot_1, align 4
  %r_7 = add nuw i32 %r_5, %r_6
  store i32 %r_7, ptr %slot_3, align 4
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_11 = load i32, ptr %slot_3, align 4
  ret i32 %r_11
}
define internal fastcc void @blood$117aafed37971c8f55b55cc42dda3819(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_1, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_2, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_3, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_4) inlinehint #0 {
entry_alloca:
  %slot_5 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_6 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_7 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_8 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_9 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_10 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  br label %bb_0
bb_0:
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_7)
  call fastcc void @blood$d07ad61ae2aa299b8941492af9093688(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_7, ptr %arg_0, ptr %arg_1, ptr %arg_2)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_8)
  call fastcc void @blood$a14ad43acbff00abe211eb5e8a43e635(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_8, ptr %arg_1, ptr %arg_2, ptr %arg_3)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_5)
  call fastcc void @blood$a3993bb3a7233144ac75469fef30752f(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_5, ptr %slot_7, ptr %slot_8)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_7)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_8)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_9)
  call fastcc void @blood$d07ad61ae2aa299b8941492af9093688(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_9, ptr %arg_1, ptr %arg_2, ptr %arg_3)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_10)
  call fastcc void @blood$a14ad43acbff00abe211eb5e8a43e635(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_10, ptr %arg_2, ptr %arg_3, ptr %arg_4)
  call void @llvm.lifetime.start.p0(i64 40, ptr %slot_6)
  call fastcc void @blood$a3993bb3a7233144ac75469fef30752f(ptr sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 %slot_6, ptr %slot_9, ptr %slot_10)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_9)
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_10)
  %r_18 = load double, ptr %slot_6, align 8
  %r_19 = load double, ptr %slot_5, align 8
  %r_20 = fsub double %r_18, %r_19
  %gep_f_2 = getelementptr inbounds i8, ptr %slot_6, i64 8
  %r_21 = load double, ptr %gep_f_2, align 8
  %gep_f_3 = getelementptr inbounds i8, ptr %slot_5, i64 8
  %r_22 = load double, ptr %gep_f_3, align 8
  %r_23 = fsub double %r_21, %r_22
  %gep_f_4 = getelementptr inbounds i8, ptr %slot_6, i64 16
  %r_24 = load double, ptr %gep_f_4, align 8
  %gep_f_5 = getelementptr inbounds i8, ptr %slot_5, i64 16
  %r_25 = load double, ptr %gep_f_5, align 8
  %r_26 = fsub double %r_24, %r_25
  %gep_f_6 = getelementptr inbounds i8, ptr %slot_6, i64 24
  %r_27 = load double, ptr %gep_f_6, align 8
  %gep_f_7 = getelementptr inbounds i8, ptr %slot_5, i64 24
  %r_28 = load double, ptr %gep_f_7, align 8
  %r_29 = fsub double %r_27, %r_28
  %gep_f_8 = getelementptr inbounds i8, ptr %slot_6, i64 32
  %r_30 = load double, ptr %gep_f_8, align 8
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_6)
  %gep_f_9 = getelementptr inbounds i8, ptr %slot_5, i64 32
  %r_31 = load double, ptr %gep_f_9, align 8
  call void @llvm.lifetime.end.p0(i64 40, ptr %slot_5)
  %r_32 = fsub double %r_30, %r_31
  store double %r_20, ptr %__sret, align 8
  %msf_11 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_23, ptr %msf_11, align 8
  %msf_12 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_26, ptr %msf_12, align 8
  %msf_13 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_29, ptr %msf_13, align 8
  %msf_14 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_32, ptr %msf_14, align 8
  ret void
}
define internal fastcc void @blood$e1eaeefde8aa16f44e2a11991af47179(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0) inlinehint #0 {
entry_alloca:
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %arg_0, align 8
  %gep_f_1 = getelementptr inbounds i8, ptr %arg_0, i64 16
  %r_1 = load double, ptr %gep_f_1, align 8
  %gep_f_2 = getelementptr inbounds i8, ptr %arg_0, i64 24
  %r_2 = load double, ptr %gep_f_2, align 8
  %gep_f_3 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_3 = load double, ptr %gep_f_3, align 8
  %gep_f_4 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_4 = load double, ptr %gep_f_4, align 8
  store double %r_0, ptr %__sret, align 8
  %msf_6 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_1, ptr %msf_6, align 8
  %msf_7 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_2, ptr %msf_7, align 8
  %msf_8 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_3, ptr %msf_8, align 8
  %msf_9 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_4, ptr %msf_9, align 8
  ret void
}
define internal fastcc void @blood$f6ebfdfc0f58fcd36d4ddbbc9d3b0730(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0) inlinehint #0 {
entry_alloca:
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %arg_0, align 8
  %gep_f_1 = getelementptr inbounds i8, ptr %arg_0, i64 24
  %r_1 = load double, ptr %gep_f_1, align 8
  %gep_f_2 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_2 = load double, ptr %gep_f_2, align 8
  %gep_f_3 = getelementptr inbounds i8, ptr %arg_0, i64 16
  %r_3 = load double, ptr %gep_f_3, align 8
  %gep_f_4 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_4 = load double, ptr %gep_f_4, align 8
  store double %r_0, ptr %__sret, align 8
  %msf_6 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_1, ptr %msf_6, align 8
  %msf_7 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_2, ptr %msf_7, align 8
  %msf_8 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_3, ptr %msf_8, align 8
  %msf_9 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_4, ptr %msf_9, align 8
  ret void
}
define internal fastcc double @blood$18a684d210102bd699eaf8fbe2ee371b(i64 noundef %arg_0, i64 noundef %arg_1, i64 noundef %arg_2) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca %S_3e05db4147c8f5b7ede4e3005c77282e, align 8
  %slot_1 = alloca i64, align 8
  %slot_2 = alloca i64, align 8
  store i64 %arg_0, ptr %slot_0, align 8
  store i64 %arg_1, ptr %slot_1, align 8
  store i64 %arg_2, ptr %slot_2, align 8
  br label %bb_0
bb_0:
  %r_0 = load i64, ptr %slot_1, align 8
  %r_1 = load i64, ptr %slot_2, align 8
  %r_2 = icmp ult i64 %r_0, %r_1
  br i1 %r_2, label %bb_1, label %bb_2, !prof !8
bb_1:
  %r_4 = load i64, ptr %slot_0, align 8
  %r_6 = load i64, ptr %slot_1, align 8
  %r_7 = mul i64 %r_6, 8
  %r_8 = add i64 %r_4, %r_7
  %gpu_p_1 = inttoptr i64 %r_8 to ptr addrspace(1)
  %r_9 = load double, ptr addrspace(1) %gpu_p_1, align 8
  ret double %r_9
bb_2:
  call void @llvm.trap()
  unreachable
}
define internal fastcc void @blood$d07ad61ae2aa299b8941492af9093688(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_1, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_2) inlinehint #0 {
entry_alloca:
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %arg_1, align 8
  %r_1 = load double, ptr %arg_0, align 8
  %r_2 = fsub double %r_0, %r_1
  %r_3 = load double, ptr %arg_2, align 8
  %r_4 = load double, ptr %arg_1, align 8
  %r_5 = fsub double %r_3, %r_4
  %r_6 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_2, double %r_5)
  %r_7 = load double, ptr %arg_1, align 8
  %r_8 = fadd double %r_7, %r_6
  %gep_f_5 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_9 = load double, ptr %gep_f_5, align 8
  %gep_f_6 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_10 = load double, ptr %gep_f_6, align 8
  %r_11 = fsub double %r_9, %r_10
  %gep_f_7 = getelementptr inbounds i8, ptr %arg_2, i64 8
  %r_12 = load double, ptr %gep_f_7, align 8
  %gep_f_8 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_13 = load double, ptr %gep_f_8, align 8
  %r_14 = fsub double %r_12, %r_13
  %r_15 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_11, double %r_14)
  %gep_f_9 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_16 = load double, ptr %gep_f_9, align 8
  %r_17 = fadd double %r_16, %r_15
  %gep_f_10 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_18 = load double, ptr %gep_f_10, align 8
  %gep_f_11 = getelementptr inbounds i8, ptr %arg_0, i64 16
  %r_19 = load double, ptr %gep_f_11, align 8
  %r_20 = fsub double %r_18, %r_19
  %gep_f_12 = getelementptr inbounds i8, ptr %arg_2, i64 16
  %r_21 = load double, ptr %gep_f_12, align 8
  %gep_f_13 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_22 = load double, ptr %gep_f_13, align 8
  %r_23 = fsub double %r_21, %r_22
  %r_24 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_20, double %r_23)
  %gep_f_14 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_25 = load double, ptr %gep_f_14, align 8
  %r_26 = fadd double %r_25, %r_24
  %gep_f_15 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_27 = load double, ptr %gep_f_15, align 8
  %gep_f_16 = getelementptr inbounds i8, ptr %arg_0, i64 24
  %r_28 = load double, ptr %gep_f_16, align 8
  %r_29 = fsub double %r_27, %r_28
  %gep_f_17 = getelementptr inbounds i8, ptr %arg_2, i64 24
  %r_30 = load double, ptr %gep_f_17, align 8
  %gep_f_18 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_31 = load double, ptr %gep_f_18, align 8
  %r_32 = fsub double %r_30, %r_31
  %r_33 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_29, double %r_32)
  %gep_f_19 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_34 = load double, ptr %gep_f_19, align 8
  %r_35 = fadd double %r_34, %r_33
  %gep_f_20 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_36 = load double, ptr %gep_f_20, align 8
  %gep_f_21 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_37 = load double, ptr %gep_f_21, align 8
  %r_38 = fsub double %r_36, %r_37
  %gep_f_22 = getelementptr inbounds i8, ptr %arg_2, i64 32
  %r_39 = load double, ptr %gep_f_22, align 8
  %gep_f_23 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_40 = load double, ptr %gep_f_23, align 8
  %r_41 = fsub double %r_39, %r_40
  %r_42 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_38, double %r_41)
  %gep_f_24 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_43 = load double, ptr %gep_f_24, align 8
  %r_44 = fadd double %r_43, %r_42
  store double %r_8, ptr %__sret, align 8
  %msf_26 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_17, ptr %msf_26, align 8
  %msf_27 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_26, ptr %msf_27, align 8
  %msf_28 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_35, ptr %msf_28, align 8
  %msf_29 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_44, ptr %msf_29, align 8
  ret void
}
define internal fastcc void @blood$a14ad43acbff00abe211eb5e8a43e635(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_1, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_2) inlinehint #0 {
entry_alloca:
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %arg_1, align 8
  %r_1 = load double, ptr %arg_0, align 8
  %r_2 = fsub double %r_0, %r_1
  %r_3 = load double, ptr %arg_2, align 8
  %r_4 = load double, ptr %arg_1, align 8
  %r_5 = fsub double %r_3, %r_4
  %r_6 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_2, double %r_5)
  %r_7 = load double, ptr %arg_1, align 8
  %r_8 = fsub double %r_7, %r_6
  %gep_f_5 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_9 = load double, ptr %gep_f_5, align 8
  %gep_f_6 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_10 = load double, ptr %gep_f_6, align 8
  %r_11 = fsub double %r_9, %r_10
  %gep_f_7 = getelementptr inbounds i8, ptr %arg_2, i64 8
  %r_12 = load double, ptr %gep_f_7, align 8
  %gep_f_8 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_13 = load double, ptr %gep_f_8, align 8
  %r_14 = fsub double %r_12, %r_13
  %r_15 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_11, double %r_14)
  %gep_f_9 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_16 = load double, ptr %gep_f_9, align 8
  %r_17 = fsub double %r_16, %r_15
  %gep_f_10 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_18 = load double, ptr %gep_f_10, align 8
  %gep_f_11 = getelementptr inbounds i8, ptr %arg_0, i64 16
  %r_19 = load double, ptr %gep_f_11, align 8
  %r_20 = fsub double %r_18, %r_19
  %gep_f_12 = getelementptr inbounds i8, ptr %arg_2, i64 16
  %r_21 = load double, ptr %gep_f_12, align 8
  %gep_f_13 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_22 = load double, ptr %gep_f_13, align 8
  %r_23 = fsub double %r_21, %r_22
  %r_24 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_20, double %r_23)
  %gep_f_14 = getelementptr inbounds i8, ptr %arg_1, i64 16
  %r_25 = load double, ptr %gep_f_14, align 8
  %r_26 = fsub double %r_25, %r_24
  %gep_f_15 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_27 = load double, ptr %gep_f_15, align 8
  %gep_f_16 = getelementptr inbounds i8, ptr %arg_0, i64 24
  %r_28 = load double, ptr %gep_f_16, align 8
  %r_29 = fsub double %r_27, %r_28
  %gep_f_17 = getelementptr inbounds i8, ptr %arg_2, i64 24
  %r_30 = load double, ptr %gep_f_17, align 8
  %gep_f_18 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_31 = load double, ptr %gep_f_18, align 8
  %r_32 = fsub double %r_30, %r_31
  %r_33 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_29, double %r_32)
  %gep_f_19 = getelementptr inbounds i8, ptr %arg_1, i64 24
  %r_34 = load double, ptr %gep_f_19, align 8
  %r_35 = fsub double %r_34, %r_33
  %gep_f_20 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_36 = load double, ptr %gep_f_20, align 8
  %gep_f_21 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_37 = load double, ptr %gep_f_21, align 8
  %r_38 = fsub double %r_36, %r_37
  %gep_f_22 = getelementptr inbounds i8, ptr %arg_2, i64 32
  %r_39 = load double, ptr %gep_f_22, align 8
  %gep_f_23 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_40 = load double, ptr %gep_f_23, align 8
  %r_41 = fsub double %r_39, %r_40
  %r_42 = call fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double %r_38, double %r_41)
  %gep_f_24 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_43 = load double, ptr %gep_f_24, align 8
  %r_44 = fsub double %r_43, %r_42
  store double %r_8, ptr %__sret, align 8
  %msf_26 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_17, ptr %msf_26, align 8
  %msf_27 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_26, ptr %msf_27, align 8
  %msf_28 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_35, ptr %msf_28, align 8
  %msf_29 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_44, ptr %msf_29, align 8
  ret void
}
define internal fastcc void @blood$a3993bb3a7233144ac75469fef30752f(ptr noalias nonnull sret(%S_00750a1c7fd05d326792d4df6d69ef5e) align 8 dereferenceable(40) %__sret, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_0, ptr noalias nonnull readonly nocapture align 8 dereferenceable(40) %arg_1) inlinehint #0 {
entry_alloca:
  %slot_2 = alloca double, align 8
  %slot_3 = alloca double, align 8
  %slot_4 = alloca double, align 8
  %slot_5 = alloca double, align 8
  %slot_6 = alloca double, align 8
  %slot_7 = alloca double, align 8
  %slot_8 = alloca double, align 8
  %slot_9 = alloca i8, align 1
  %slot_10 = alloca %S_00750a1c7fd05d326792d4df6d69ef5e, align 8
  %slot_11 = alloca double, align 8
  %slot_12 = alloca double, align 8
  %slot_13 = alloca double, align 8
  %slot_14 = alloca double, align 8
  %slot_15 = alloca double, align 8
  %slot_16 = alloca double, align 8
  %slot_17 = alloca double, align 8
  %slot_19 = alloca double, align 8
  %slot_20 = alloca double, align 8
  %slot_21 = alloca double, align 8
  br label %bb_0
bb_0:
  %r_0 = bitcast i64 4608983858650965606 to double
  %gep_f_0 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_1 = load double, ptr %gep_f_0, align 8
  %r_2 = fmul double %r_0, %r_1
  %r_3 = load double, ptr %arg_0, align 8
  %r_4 = fdiv double %r_2, %r_3
  %r_5 = call double @llvm.sqrt.f64(double %r_4)
  store double %r_5, ptr %slot_2, align 8
  %r_6 = bitcast i64 4608983858650965606 to double
  %gep_f_2 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_7 = load double, ptr %gep_f_2, align 8
  %r_8 = fmul double %r_6, %r_7
  %r_9 = load double, ptr %arg_1, align 8
  %r_10 = fdiv double %r_8, %r_9
  %r_11 = call double @llvm.sqrt.f64(double %r_10)
  store double %r_11, ptr %slot_3, align 8
  %gep_f_4 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_12 = load double, ptr %gep_f_4, align 8
  %r_13 = load double, ptr %slot_2, align 8
  %r_14 = fsub double %r_12, %r_13
  %gep_f_5 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_15 = load double, ptr %gep_f_5, align 8
  %r_16 = load double, ptr %slot_3, align 8
  %r_17 = fsub double %r_15, %r_16
  %r_18 = call fastcc double @blood$c95fc2e83aeddab269122d0b54f5a22b(double %r_14, double %r_17)
  store double %r_18, ptr %slot_4, align 8
  %gep_f_6 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_19 = load double, ptr %gep_f_6, align 8
  %r_20 = load double, ptr %slot_2, align 8
  %r_21 = fadd double %r_19, %r_20
  %gep_f_7 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_22 = load double, ptr %gep_f_7, align 8
  %r_23 = load double, ptr %slot_3, align 8
  %r_24 = fadd double %r_22, %r_23
  %r_25 = call fastcc double @blood$4951ad6f5706c0d5c0b3fa168ec10104(double %r_21, double %r_24)
  store double %r_25, ptr %slot_5, align 8
  %r_26 = load double, ptr %slot_4, align 8
  %gep_f_8 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_27 = load double, ptr %gep_f_8, align 8
  %r_28 = fsub double %r_26, %r_27
  %r_29 = load double, ptr %arg_0, align 8
  %r_30 = fmul double %r_29, %r_28
  store double %r_30, ptr %slot_6, align 8
  %r_31 = load double, ptr %slot_5, align 8
  %gep_f_10 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_32 = load double, ptr %gep_f_10, align 8
  %r_33 = fsub double %r_31, %r_32
  %r_34 = load double, ptr %arg_1, align 8
  %r_35 = fmul double %r_34, %r_33
  store double %r_35, ptr %slot_7, align 8
  %gep_f_12 = getelementptr inbounds i8, ptr %arg_1, i64 32
  %r_36 = load double, ptr %gep_f_12, align 8
  %gep_f_13 = getelementptr inbounds i8, ptr %arg_0, i64 32
  %r_37 = load double, ptr %gep_f_13, align 8
  %r_38 = fsub double %r_36, %r_37
  %r_39 = load double, ptr %slot_6, align 8
  %gep_f_14 = getelementptr inbounds i8, ptr %arg_0, i64 8
  %r_40 = load double, ptr %gep_f_14, align 8
  %r_41 = fmul double %r_39, %r_40
  %r_42 = fadd double %r_38, %r_41
  %r_43 = load double, ptr %slot_7, align 8
  %gep_f_15 = getelementptr inbounds i8, ptr %arg_1, i64 8
  %r_44 = load double, ptr %gep_f_15, align 8
  %r_45 = fmul double %r_43, %r_44
  %r_46 = fsub double %r_42, %r_45
  %r_47 = load double, ptr %slot_6, align 8
  %r_48 = load double, ptr %slot_7, align 8
  %r_49 = fsub double %r_47, %r_48
  %r_50 = fdiv double %r_46, %r_49
  store double %r_50, ptr %slot_8, align 8
  %r_51 = bitcast i64 0 to double
  %r_52 = load double, ptr %slot_8, align 8
  %r_53 = fcmp oge double %r_52, %r_51
  %bz8_16 = zext i1 %r_53 to i8
  store i8 %bz8_16, ptr %slot_9, align 1
  %r_54.b8 = load i8, ptr %slot_9, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_54 = trunc i8 %r_54.b8 to i1
  br i1 %r_54, label %bb_2, label %bb_3
bb_1:
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %slot_10, ptr nonnull align 8 %arg_1, i64 40, i1 false)
  br label %bb_4
bb_2:
  call void @llvm.memcpy.p0.p0.i64(ptr nonnull align 8 %slot_10, ptr nonnull align 8 %arg_0, i64 40, i1 false)
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_58.b8 = load i8, ptr %slot_9, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_58 = trunc i8 %r_58.b8 to i1
  br i1 %r_58, label %bb_6, label %bb_7
bb_5:
  %r_61 = load double, ptr %slot_5, align 8
  store double %r_61, ptr %slot_19, align 8
  br label %bb_8
bb_6:
  %r_59 = load double, ptr %slot_4, align 8
  store double %r_59, ptr %slot_19, align 8
  br label %bb_8
bb_7:
  br label %bb_5
bb_8:
  %r_60 = load double, ptr %slot_19, align 8
  store double %r_60, ptr %slot_11, align 8
  %r_62.b8 = load i8, ptr %slot_9, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_62 = trunc i8 %r_62.b8 to i1
  br i1 %r_62, label %bb_10, label %bb_11
bb_9:
  %r_65 = load double, ptr %slot_7, align 8
  store double %r_65, ptr %slot_20, align 8
  br label %bb_12
bb_10:
  %r_63 = load double, ptr %slot_6, align 8
  store double %r_63, ptr %slot_20, align 8
  br label %bb_12
bb_11:
  br label %bb_9
bb_12:
  %r_64 = load double, ptr %slot_20, align 8
  store double %r_64, ptr %slot_12, align 8
  %r_66.b8 = load i8, ptr %slot_9, align 1, !range !{i8 0, i8 2}, !noundef !{}
  %r_66 = trunc i8 %r_66.b8 to i1
  br i1 %r_66, label %bb_14, label %bb_15
bb_13:
  %r_71 = load double, ptr %slot_5, align 8
  %r_70 = bitcast i64 0 to double
  %r_72 = call fastcc double @blood$4951ad6f5706c0d5c0b3fa168ec10104(double %r_71, double %r_70)
  store double %r_72, ptr %slot_21, align 8
  br label %bb_16
bb_14:
  %r_68 = load double, ptr %slot_4, align 8
  %r_67 = bitcast i64 0 to double
  %r_69 = call fastcc double @blood$c95fc2e83aeddab269122d0b54f5a22b(double %r_68, double %r_67)
  store double %r_69, ptr %slot_21, align 8
  br label %bb_16
bb_15:
  br label %bb_13
bb_16:
  %r_73 = load double, ptr %slot_21, align 8
  store double %r_73, ptr %slot_13, align 8
  %r_74 = bitcast i64 4612811918334230528 to double
  %gep_f_17 = getelementptr inbounds i8, ptr %slot_10, i64 32
  %r_75 = load double, ptr %gep_f_17, align 8
  %r_76 = fmul double %r_75, %r_74
  %r_77 = bitcast i64 4602678819172646912 to double
  %r_78 = load double, ptr %slot_10, align 8
  %r_79 = fmul double %r_77, %r_78
  %gep_f_19 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_80 = load double, ptr %gep_f_19, align 8
  %gep_f_20 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_81 = load double, ptr %gep_f_20, align 8
  %r_82 = fmul double %r_80, %r_81
  %gep_f_21 = getelementptr inbounds i8, ptr %slot_10, i64 16
  %r_83 = load double, ptr %gep_f_21, align 8
  %gep_f_22 = getelementptr inbounds i8, ptr %slot_10, i64 16
  %r_84 = load double, ptr %gep_f_22, align 8
  %r_85 = fmul double %r_83, %r_84
  %r_86 = fadd double %r_82, %r_85
  %gep_f_23 = getelementptr inbounds i8, ptr %slot_10, i64 24
  %r_87 = load double, ptr %gep_f_23, align 8
  %gep_f_24 = getelementptr inbounds i8, ptr %slot_10, i64 24
  %r_88 = load double, ptr %gep_f_24, align 8
  %r_89 = fmul double %r_87, %r_88
  %r_90 = fadd double %r_86, %r_89
  %r_91 = fmul double %r_79, %r_90
  %r_92 = fadd double %r_76, %r_91
  store double %r_92, ptr %slot_14, align 8
  %r_93 = load double, ptr %slot_11, align 8
  %r_94 = load double, ptr %slot_8, align 8
  %r_95 = fsub double %r_93, %r_94
  %r_96 = load double, ptr %slot_12, align 8
  %r_97 = fdiv double %r_96, %r_95
  store double %r_97, ptr %slot_15, align 8
  %r_98 = load double, ptr %slot_14, align 8
  %r_99 = load double, ptr %slot_10, align 8
  %r_100 = fdiv double %r_98, %r_99
  %r_101 = load double, ptr %slot_8, align 8
  %gep_f_26 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_102 = load double, ptr %gep_f_26, align 8
  %r_103 = fsub double %r_101, %r_102
  %gep_f_27 = getelementptr inbounds i8, ptr %slot_10, i64 32
  %r_104 = load double, ptr %gep_f_27, align 8
  %r_105 = load double, ptr %slot_12, align 8
  %r_106 = fdiv double %r_104, %r_105
  %r_107 = load double, ptr %slot_8, align 8
  %r_108 = fadd double %r_107, %r_106
  %r_109 = fmul double %r_103, %r_108
  %r_110 = fadd double %r_100, %r_109
  %r_111 = load double, ptr %slot_15, align 8
  %r_112 = fmul double %r_111, %r_110
  store double %r_112, ptr %slot_16, align 8
  %r_113 = load double, ptr %slot_10, align 8
  %gep_f_29 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_114 = load double, ptr %gep_f_29, align 8
  %r_115 = fmul double %r_113, %r_114
  store double %r_115, ptr %slot_17, align 8
  %r_116 = load double, ptr %slot_15, align 8
  %r_117 = load double, ptr %slot_10, align 8
  %r_118 = fsub double %r_116, %r_117
  %r_119 = load double, ptr %slot_13, align 8
  %r_120 = fmul double %r_119, %r_118
  %r_121 = load double, ptr %slot_17, align 8
  %r_122 = fadd double %r_121, %r_120
  %r_123 = load double, ptr %slot_17, align 8
  %gep_f_31 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_124 = load double, ptr %gep_f_31, align 8
  %r_125 = fmul double %r_123, %r_124
  %gep_f_32 = getelementptr inbounds i8, ptr %slot_10, i64 32
  %r_126 = load double, ptr %gep_f_32, align 8
  %r_127 = fadd double %r_125, %r_126
  %r_128 = load double, ptr %slot_15, align 8
  %r_129 = load double, ptr %slot_8, align 8
  %r_130 = fmul double %r_128, %r_129
  %r_131 = load double, ptr %slot_10, align 8
  %gep_f_34 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_132 = load double, ptr %gep_f_34, align 8
  %r_133 = fmul double %r_131, %r_132
  %r_134 = fsub double %r_130, %r_133
  %r_135 = load double, ptr %slot_13, align 8
  %r_136 = fmul double %r_135, %r_134
  %r_137 = fadd double %r_127, %r_136
  %r_138 = load double, ptr %slot_17, align 8
  %gep_f_35 = getelementptr inbounds i8, ptr %slot_10, i64 16
  %r_139 = load double, ptr %gep_f_35, align 8
  %r_140 = fmul double %r_138, %r_139
  %r_141 = load double, ptr %slot_15, align 8
  %gep_f_36 = getelementptr inbounds i8, ptr %slot_10, i64 16
  %r_142 = load double, ptr %gep_f_36, align 8
  %r_143 = fmul double %r_141, %r_142
  %r_144 = load double, ptr %slot_10, align 8
  %gep_f_38 = getelementptr inbounds i8, ptr %slot_10, i64 16
  %r_145 = load double, ptr %gep_f_38, align 8
  %r_146 = fmul double %r_144, %r_145
  %r_147 = fsub double %r_143, %r_146
  %r_148 = load double, ptr %slot_13, align 8
  %r_149 = fmul double %r_148, %r_147
  %r_150 = fadd double %r_140, %r_149
  %r_151 = load double, ptr %slot_17, align 8
  %gep_f_39 = getelementptr inbounds i8, ptr %slot_10, i64 24
  %r_152 = load double, ptr %gep_f_39, align 8
  %r_153 = fmul double %r_151, %r_152
  %r_154 = load double, ptr %slot_15, align 8
  %gep_f_40 = getelementptr inbounds i8, ptr %slot_10, i64 24
  %r_155 = load double, ptr %gep_f_40, align 8
  %r_156 = fmul double %r_154, %r_155
  %r_157 = load double, ptr %slot_10, align 8
  %gep_f_42 = getelementptr inbounds i8, ptr %slot_10, i64 24
  %r_158 = load double, ptr %gep_f_42, align 8
  %r_159 = fmul double %r_157, %r_158
  %r_160 = fsub double %r_156, %r_159
  %r_161 = load double, ptr %slot_13, align 8
  %r_162 = fmul double %r_161, %r_160
  %r_163 = fadd double %r_153, %r_162
  %r_164 = load double, ptr %slot_14, align 8
  %gep_f_43 = getelementptr inbounds i8, ptr %slot_10, i64 32
  %r_165 = load double, ptr %gep_f_43, align 8
  %r_166 = fadd double %r_164, %r_165
  %gep_f_44 = getelementptr inbounds i8, ptr %slot_10, i64 8
  %r_167 = load double, ptr %gep_f_44, align 8
  %r_168 = fmul double %r_166, %r_167
  %r_169 = load double, ptr %slot_16, align 8
  %r_170 = load double, ptr %slot_14, align 8
  %r_171 = fsub double %r_169, %r_170
  %r_172 = load double, ptr %slot_13, align 8
  %r_173 = fmul double %r_172, %r_171
  %r_174 = fadd double %r_168, %r_173
  store double %r_122, ptr %__sret, align 8
  %msf_46 = getelementptr inbounds i8, ptr %__sret, i64 8
  store double %r_137, ptr %msf_46, align 8
  %msf_47 = getelementptr inbounds i8, ptr %__sret, i64 16
  store double %r_150, ptr %msf_47, align 8
  %msf_48 = getelementptr inbounds i8, ptr %__sret, i64 24
  store double %r_163, ptr %msf_48, align 8
  %msf_49 = getelementptr inbounds i8, ptr %__sret, i64 32
  store double %r_174, ptr %msf_49, align 8
  ret void
}
define internal fastcc double @blood$b532d5ec0795436abef4cdccee25f70e(double noundef %arg_0, double noundef %arg_1) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca double, align 8
  %slot_1 = alloca double, align 8
  %slot_2 = alloca double, align 8
  %slot_3 = alloca double, align 8
  store double %arg_0, ptr %slot_0, align 8
  store double %arg_1, ptr %slot_1, align 8
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %slot_0, align 8
  %r_1 = load double, ptr %slot_1, align 8
  %r_2 = fmul double %r_0, %r_1
  store double %r_2, ptr %slot_2, align 8
  %r_3 = bitcast i64 0 to double
  %r_4 = load double, ptr %slot_2, align 8
  %r_5 = fcmp ogt double %r_4, %r_3
  br i1 %r_5, label %bb_2, label %bb_3
bb_1:
  %r_11 = bitcast i64 0 to double
  store double %r_11, ptr %slot_3, align 8
  br label %bb_4
bb_2:
  %r_6 = load double, ptr %slot_0, align 8
  %r_7 = load double, ptr %slot_1, align 8
  %r_8 = fadd double %r_6, %r_7
  %r_9 = load double, ptr %slot_2, align 8
  %r_10 = fdiv double %r_9, %r_8
  store double %r_10, ptr %slot_3, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_12 = load double, ptr %slot_3, align 8
  ret double %r_12
}
define internal fastcc double @blood$c95fc2e83aeddab269122d0b54f5a22b(double noundef %arg_0, double noundef %arg_1) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca double, align 8
  %slot_1 = alloca double, align 8
  %slot_2 = alloca double, align 8
  store double %arg_0, ptr %slot_0, align 8
  store double %arg_1, ptr %slot_1, align 8
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %slot_0, align 8
  %r_1 = load double, ptr %slot_1, align 8
  %r_2 = fcmp olt double %r_0, %r_1
  br i1 %r_2, label %bb_2, label %bb_3
bb_1:
  %r_5 = load double, ptr %slot_1, align 8
  store double %r_5, ptr %slot_2, align 8
  br label %bb_4
bb_2:
  %r_3 = load double, ptr %slot_0, align 8
  store double %r_3, ptr %slot_2, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_4 = load double, ptr %slot_2, align 8
  ret double %r_4
}
define internal fastcc double @blood$4951ad6f5706c0d5c0b3fa168ec10104(double noundef %arg_0, double noundef %arg_1) inlinehint #0 {
entry_alloca:
  %slot_0 = alloca double, align 8
  %slot_1 = alloca double, align 8
  %slot_2 = alloca double, align 8
  store double %arg_0, ptr %slot_0, align 8
  store double %arg_1, ptr %slot_1, align 8
  br label %bb_0
bb_0:
  %r_0 = load double, ptr %slot_0, align 8
  %r_1 = load double, ptr %slot_1, align 8
  %r_2 = fcmp ogt double %r_0, %r_1
  br i1 %r_2, label %bb_2, label %bb_3
bb_1:
  %r_5 = load double, ptr %slot_1, align 8
  store double %r_5, ptr %slot_2, align 8
  br label %bb_4
bb_2:
  %r_3 = load double, ptr %slot_0, align 8
  store double %r_3, ptr %slot_2, align 8
  br label %bb_4
bb_3:
  br label %bb_1
bb_4:
  %r_4 = load double, ptr %slot_2, align 8
  ret double %r_4
}
define ptx_kernel void @euler_stage(i64 %k_0, i64 %k_1, i64 %k_2, i32 %k_3, i32 %k_4, i32 %k_5, double %k_6, double %k_7, double %k_8) #10 {
entry:
  %_u = call fastcc i8 @blood$c6369fd019f6d43801f6f58bce7a0719(i64 %k_0, i64 %k_1, i64 %k_2, i32 %k_3, i32 %k_4, i32 %k_5, double %k_6, double %k_7, double %k_8) convergent
  ret void
}
define ptx_kernel void @euler_init(i64 %k_0, i32 %k_1, i32 %k_2, i32 %k_3, i32 %k_4) #11 {
entry:
  %_u = call fastcc i8 @blood$91875ac1c90e32b495ba22d886424951(i64 %k_0, i32 %k_1, i32 %k_2, i32 %k_3, i32 %k_4) convergent
  ret void
}
attributes #0 = { nounwind convergent }
attributes #10 = { nounwind convergent }
attributes #11 = { nounwind convergent }
!0 = !{!"branch_weights", i32 1, i32 10000}
!1 = !{!"branch_weights", i32 10000, i32 1}
!2 = !{i32 0, i32 2147483647}
!3 = !{i32 1, i32 1025}
!4 = !{i32 0, i32 1024}
!5 = !{i32 0, i32 65535}
!6 = !{i32 1, i32 65}
!7 = !{i32 0, i32 64}
!8 = !{!"branch_weights", i32 10000, i32 1}
